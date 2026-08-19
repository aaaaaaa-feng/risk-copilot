"""Tamper-evident local audit events with an HMAC chain and sealed head."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
import tempfile
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .models import AuditEventView


class AuditIntegrityError(RuntimeError):
    """Raised when audit storage cannot safely accept an event."""


@dataclass(frozen=True, slots=True)
class AuditEventInput:
    action: str
    status: str
    request_id: str
    object_id: str | None = None
    plan_hash: str | None = None
    rows_returned: int | None = None
    duration_ms: int | None = None
    reason_code: str | None = None
    subject: str = "local_user"


@dataclass(frozen=True, slots=True)
class AuditVerificationResult:
    valid: bool
    events_checked: int
    first_invalid_sequence: int | None = None


def load_or_create_hmac_key(path: Path) -> bytes:
    path = path.expanduser().absolute()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise AuditIntegrityError("audit key must not be a symbolic link")
    no_follow = getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | no_follow, 0o600)
    except FileExistsError:
        try:
            descriptor = os.open(path, os.O_RDONLY | no_follow)
        except OSError as exc:
            raise AuditIntegrityError("audit key cannot be opened safely") from exc
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise AuditIntegrityError("audit key must be a regular file")
            with os.fdopen(descriptor, "rb", closefd=False) as handle:
                key = handle.read(33)
        finally:
            os.close(descriptor)
    else:
        try:
            key = secrets.token_bytes(32)
            if os.write(descriptor, key) != len(key):
                raise AuditIntegrityError("audit key write was incomplete")
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    os.chmod(path, 0o600)
    if len(key) != 32:
        raise AuditIntegrityError("audit HMAC key must contain exactly 32 bytes")
    return key


class AuditStore:
    def __init__(self, database_path: Path, key: bytes) -> None:
        database_path = database_path.expanduser()
        if database_path.is_symlink():
            raise AuditIntegrityError("audit database must not be a symbolic link")
        self.database_path = database_path.resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.head_path = self.database_path.with_suffix(".audit-head.json")
        self._key = key
        # API sync handlers can run in parallel threads. Serialize the database row
        # and its separately sealed head so a slower writer cannot regress the head.
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    sequence INTEGER PRIMARY KEY,
                    event_id TEXT NOT NULL UNIQUE,
                    occurred_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    object_id TEXT,
                    plan_hash TEXT,
                    rows_returned INTEGER,
                    duration_ms INTEGER,
                    reason_code TEXT,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                )
                """
            )
        finally:
            connection.close()
        os.chmod(self.database_path, 0o600)

    @staticmethod
    def _payload(row: dict[str, object]) -> bytes:
        ordered = {
            "sequence": row["sequence"],
            "event_id": row["event_id"],
            "occurred_at": row["occurred_at"],
            "action": row["action"],
            "status": row["status"],
            "request_id": row["request_id"],
            "subject": row["subject"],
            "object_id": row["object_id"],
            "plan_hash": row["plan_hash"],
            "rows_returned": row["rows_returned"],
            "duration_ms": row["duration_ms"],
            "reason_code": row["reason_code"],
        }
        return json.dumps(
            ordered, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()

    def _event_hash(self, previous_hash: str, row: dict[str, object]) -> str:
        message = b"risk-copilot-audit-v1\0" + previous_hash.encode() + b"\0" + self._payload(row)
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def _head_document(self, sequence: int, event_hash: str) -> dict[str, object]:
        content = f"risk-copilot-audit-head-v1\0{sequence}\0{event_hash}".encode()
        return {
            "version": 1,
            "sequence": sequence,
            "event_hash": event_hash,
            "mac": hmac.new(self._key, content, hashlib.sha256).hexdigest(),
        }

    def _write_head(self, sequence: int, event_hash: str) -> None:
        document = self._head_document(sequence, event_hash)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="audit-head-", suffix=".tmp", dir=self.head_path.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(
                    document, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                )
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary_name, 0o600)
            os.replace(temporary_name, self.head_path)
        finally:
            Path(temporary_name).unlink(missing_ok=True)

    def append(self, event: AuditEventInput) -> str:
        with self._lock:
            return self._append(event)

    def _append(self, event: AuditEventInput) -> str:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            last = connection.execute(
                "SELECT sequence, event_hash FROM audit_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            sequence = int(last["sequence"]) + 1 if last else 1
            previous_hash = str(last["event_hash"]) if last else "0" * 64
            row: dict[str, object] = {
                "sequence": sequence,
                "event_id": str(uuid.uuid4()),
                "occurred_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
                "action": event.action,
                "status": event.status,
                "request_id": event.request_id,
                "subject": event.subject,
                "object_id": event.object_id,
                "plan_hash": event.plan_hash,
                "rows_returned": event.rows_returned,
                "duration_ms": event.duration_ms,
                "reason_code": event.reason_code,
            }
            event_hash = self._event_hash(previous_hash, row)
            connection.execute(
                """
                INSERT INTO audit_events(
                    sequence, event_id, occurred_at, action, status, request_id, subject,
                    object_id, plan_hash, rows_returned, duration_ms, reason_code,
                    previous_hash, event_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sequence,
                    row["event_id"],
                    row["occurred_at"],
                    row["action"],
                    row["status"],
                    row["request_id"],
                    row["subject"],
                    row["object_id"],
                    row["plan_hash"],
                    row["rows_returned"],
                    row["duration_ms"],
                    row["reason_code"],
                    previous_hash,
                    event_hash,
                ),
            )
            connection.execute("COMMIT")
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
        # A stale or missing head fails verification, so a crash cannot silently weaken integrity.
        self._write_head(sequence, event_hash)
        return str(row["event_id"])

    def verify(self) -> AuditVerificationResult:
        with self._lock:
            return self._verify()

    def recent_events(self, limit: int = 50) -> list[AuditEventView]:
        """Return a safe projection that never includes request bodies, rows, tokens or hashes."""

        bounded_limit = max(1, min(limit, 200))
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    """
                    SELECT sequence, occurred_at, action, status, object_id, plan_hash,
                           rows_returned, duration_ms, reason_code
                    FROM audit_events
                    ORDER BY sequence DESC
                    LIMIT ?
                    """,
                    (bounded_limit,),
                ).fetchall()
            finally:
                connection.close()
        return [
            AuditEventView(
                sequence=int(row["sequence"]),
                occurred_at=str(row["occurred_at"]),
                action=str(row["action"]),
                status=str(row["status"]),
                object_id=str(row["object_id"]) if row["object_id"] is not None else None,
                plan_hash_prefix=(
                    str(row["plan_hash"])[:12] if row["plan_hash"] is not None else None
                ),
                rows_returned=(
                    int(row["rows_returned"]) if row["rows_returned"] is not None else None
                ),
                duration_ms=(int(row["duration_ms"]) if row["duration_ms"] is not None else None),
                reason_code=(str(row["reason_code"]) if row["reason_code"] is not None else None),
            )
            for row in rows
        ]

    def _verify(self) -> AuditVerificationResult:
        connection = self._connect()
        try:
            rows = connection.execute("SELECT * FROM audit_events ORDER BY sequence ASC").fetchall()
        finally:
            connection.close()

        previous_hash = "0" * 64
        for index, sqlite_row in enumerate(rows, start=1):
            row = dict(sqlite_row)
            if int(row["sequence"]) != index or row["previous_hash"] != previous_hash:
                return AuditVerificationResult(False, index - 1, index)
            expected = self._event_hash(previous_hash, row)
            if not hmac.compare_digest(expected, str(row["event_hash"])):
                return AuditVerificationResult(False, index - 1, index)
            previous_hash = str(row["event_hash"])

        if not rows:
            if self.head_path.exists():
                return AuditVerificationResult(False, 0, 1)
            return AuditVerificationResult(True, 0)
        if not self.head_path.is_file() or self.head_path.is_symlink():
            return AuditVerificationResult(False, len(rows), len(rows))
        try:
            head = json.loads(self.head_path.read_text(encoding="utf-8"))
            sequence = int(head["sequence"])
            event_hash = str(head["event_hash"])
            supplied_mac = str(head["mac"])
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            return AuditVerificationResult(False, len(rows), len(rows))
        expected_head = self._head_document(sequence, event_hash)
        if not hmac.compare_digest(str(expected_head["mac"]), supplied_mac):
            return AuditVerificationResult(False, len(rows), len(rows))
        last = rows[-1]
        if sequence != int(last["sequence"]) or event_hash != str(last["event_hash"]):
            return AuditVerificationResult(False, len(rows), len(rows))
        return AuditVerificationResult(True, len(rows))
