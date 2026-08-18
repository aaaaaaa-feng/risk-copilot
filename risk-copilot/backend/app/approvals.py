"""Short-lived, single-use approvals bound to an exact query plan hash."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .models import QueryPlan
from .query_compiler import CompiledQuery


class ApprovalError(RuntimeError):
    def __init__(self, reason_code: str, safe_message: str) -> None:
        super().__init__(safe_message)
        self.reason_code = reason_code
        self.safe_message = safe_message


@dataclass(frozen=True, slots=True)
class ApprovalPreview:
    preview_id: str
    approval_token: str
    expires_epoch: int

    @property
    def expires_at(self) -> str:
        return datetime.fromtimestamp(self.expires_epoch, UTC).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class StoredPreview:
    preview_id: str
    plan_json: str
    query_hash: str

    def plan(self) -> QueryPlan:
        return QueryPlan.model_validate_json(self.plan_json)


class ApprovalStore:
    def __init__(self, database_path: Path, signing_key: bytes, ttl_seconds: int) -> None:
        self.database_path = database_path.expanduser().resolve()
        self.signing_key = signing_key
        self.ttl_seconds = ttl_seconds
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
                CREATE TABLE IF NOT EXISTS query_previews (
                    preview_id TEXT PRIMARY KEY,
                    plan_json TEXT NOT NULL,
                    query_hash TEXT NOT NULL,
                    expires_epoch INTEGER NOT NULL,
                    consumed_epoch INTEGER,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_query_previews_expiry "
                "ON query_previews(expires_epoch)"
            )
        finally:
            connection.close()

    def _token(self, preview_id: str, query_hash: str, expires_epoch: int) -> str:
        message = f"risk-copilot-approval-v1\0{preview_id}\0{query_hash}\0{expires_epoch}".encode()
        mac = hmac.new(self.signing_key, message, hashlib.sha256).hexdigest()
        return f"v1.{mac}"

    def create(self, compiled: CompiledQuery) -> ApprovalPreview:
        preview_id = secrets.token_urlsafe(24)
        expires_epoch = int(time.time()) + self.ttl_seconds
        plan_json = json.dumps(
            compiled.plan.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        connection = self._connect()
        try:
            connection.execute(
                """
                INSERT INTO query_previews(
                    preview_id, plan_json, query_hash, expires_epoch, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    preview_id,
                    plan_json,
                    compiled.query_hash,
                    expires_epoch,
                    datetime.now(UTC).isoformat(timespec="milliseconds"),
                ),
            )
        finally:
            connection.close()
        return ApprovalPreview(
            preview_id=preview_id,
            approval_token=self._token(preview_id, compiled.query_hash, expires_epoch),
            expires_epoch=expires_epoch,
        )

    def consume(self, preview_id: str, token: str) -> StoredPreview:
        now = int(time.time())
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM query_previews WHERE preview_id = ?", (preview_id,)
            ).fetchone()
            if row is None:
                raise ApprovalError("preview_not_found", "查询预览不存在。")
            expected = self._token(preview_id, str(row["query_hash"]), int(row["expires_epoch"]))
            if not hmac.compare_digest(expected, token):
                raise ApprovalError("approval_invalid", "批准凭证无效或已被篡改。")
            if row["consumed_epoch"] is not None:
                raise ApprovalError("approval_replayed", "批准凭证已使用，不能重复执行。")
            if int(row["expires_epoch"]) < now:
                raise ApprovalError("approval_expired", "查询预览已过期，请重新生成。")
            updated = connection.execute(
                """
                UPDATE query_previews
                SET consumed_epoch = ?
                WHERE preview_id = ? AND consumed_epoch IS NULL
                """,
                (now, preview_id),
            )
            if updated.rowcount != 1:
                raise ApprovalError("approval_replayed", "批准凭证已使用，不能重复执行。")
            connection.execute("COMMIT")
            return StoredPreview(
                preview_id=preview_id,
                plan_json=str(row["plan_json"]),
                query_hash=str(row["query_hash"]),
            )
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
