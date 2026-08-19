from __future__ import annotations

import sqlite3
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.app.approvals import ApprovalError, ApprovalStore
from backend.app.audit import AuditEventInput, AuditStore, load_or_create_hmac_key
from backend.app.catalog import SYNTHETIC_CREDIT_CATALOG
from backend.app.models import DateWindow, QueryPlan
from backend.app.query_compiler import QueryCompiler


def _compiled_query():
    plan = QueryPlan(
        dimensions=["channel"],
        metrics=["application_count"],
        date_window=DateWindow(start="2025-01-01", end="2025-03-31"),
    )
    return QueryCompiler(SYNTHETIC_CREDIT_CATALOG, max_rows=25).compile(plan)


def test_key_creation_and_audit_chain(tmp_path: Path) -> None:
    key_path = tmp_path / "secrets" / "audit.key"
    key = load_or_create_hmac_key(key_path)
    store = AuditStore(tmp_path / "app.db", key)
    store.append(AuditEventInput(action="preview", status="success", request_id="req-1"))
    store.append(AuditEventInput(action="execute", status="success", request_id="req-2"))

    result = store.verify()
    assert result.valid is True
    assert result.events_checked == 2
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
    assert load_or_create_hmac_key(key_path) == key


def test_audit_field_tampering_is_detected(tmp_path: Path) -> None:
    key = b"k" * 32
    path = tmp_path / "app.db"
    store = AuditStore(path, key)
    store.append(AuditEventInput(action="execute", status="success", request_id="req-1"))

    connection = sqlite3.connect(path)
    try:
        connection.execute("UPDATE audit_events SET status = 'error' WHERE sequence = 1")
        connection.commit()
    finally:
        connection.close()

    result = store.verify()
    assert result.valid is False
    assert result.first_invalid_sequence == 1


def test_audit_tail_deletion_is_detected_by_sealed_head(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    store = AuditStore(path, b"k" * 32)
    store.append(AuditEventInput(action="one", status="success", request_id="req-1"))
    store.append(AuditEventInput(action="two", status="success", request_id="req-2"))

    connection = sqlite3.connect(path)
    try:
        connection.execute("DELETE FROM audit_events WHERE sequence = 2")
        connection.commit()
    finally:
        connection.close()

    assert store.verify().valid is False


def test_concurrent_audit_appends_keep_head_and_chain_consistent(tmp_path: Path) -> None:
    store = AuditStore(tmp_path / "app.db", b"k" * 32)

    def append_event(index: int) -> None:
        store.append(
            AuditEventInput(action="concurrent", status="success", request_id=f"req-{index}")
        )

    with ThreadPoolExecutor(max_workers=6) as executor:
        list(executor.map(append_event, range(24)))

    result = store.verify()
    assert result.valid is True
    assert result.events_checked == 24


def test_approval_is_bound_and_single_use(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    AuditStore(path, b"a" * 32)
    approvals = ApprovalStore(path, b"a" * 32, ttl_seconds=60)
    compiled = _compiled_query()
    preview = approvals.create(compiled)

    stored = approvals.consume(preview.preview_id, preview.approval_token)
    assert stored.query_hash == compiled.query_hash
    assert stored.plan() == compiled.plan

    with pytest.raises(ApprovalError, match="不能重复执行") as replay:
        approvals.consume(preview.preview_id, preview.approval_token)
    assert replay.value.reason_code == "approval_replayed"


def test_modified_approval_token_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    AuditStore(path, b"a" * 32)
    approvals = ApprovalStore(path, b"a" * 32, ttl_seconds=60)
    preview = approvals.create(_compiled_query())
    replacement = "1" if preview.approval_token[-1] != "1" else "0"
    tampered_token = preview.approval_token[:-1] + replacement

    with pytest.raises(ApprovalError) as invalid:
        approvals.consume(preview.preview_id, tampered_token)
    assert invalid.value.reason_code == "approval_invalid"


def test_expired_approval_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    AuditStore(path, b"a" * 32)
    approvals = ApprovalStore(path, b"a" * 32, ttl_seconds=60)
    preview = approvals.create(_compiled_query())

    with (
        patch("backend.app.approvals.time.time", return_value=preview.expires_epoch + 1),
        pytest.raises(ApprovalError) as expired,
    ):
        approvals.consume(preview.preview_id, preview.approval_token)
    assert expired.value.reason_code == "approval_expired"
