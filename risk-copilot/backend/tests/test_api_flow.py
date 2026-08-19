from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.main import create_app

VALID_PROMPT = "查询 2025-01-01 到 2025-03-31 各渠道申请量和两年严重逾期率"
pytestmark = pytest.mark.anyio


async def test_health_discloses_truthful_runtime_mode(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": "0.4.0",
        "access_mode": "loopback_only",
        "data_mode": "synthetic_demo_only",
        "llm_mode": "disabled",
        "database_mode": "sqlite_read_only",
        "audit_integrity": "hmac_chain",
    }
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


async def test_draft_execute_and_replay_block(client: AsyncClient) -> None:
    draft = await client.post("/api/v1/data-agent/drafts", json={"prompt": VALID_PROMPT})
    assert draft.status_code == 200
    body = draft.json()
    assert body["status"] == "preview_ready"
    assert "?" in body["preview"]["sql"]
    assert body["preview"]["data_notice"] == "synthetic_demo_only"

    execution_payload = {
        "preview_id": body["preview"]["preview_id"],
        "approval_token": body["preview"]["approval_token"],
        "confirmed": True,
    }
    result = await client.post("/api/v1/data-agent/executions", json=execution_payload)
    assert result.status_code == 200
    result_body = result.json()
    assert result_body["columns"] == [
        "channel",
        "application_count",
        "serious_delinquency_rate",
    ]
    assert result_body["row_count"] == 4
    assert {row["channel"] for row in result_body["rows"]} == {
        "APP",
        "Web",
        "小程序",
        "线下",
    }
    assert result_body["data_notice"] == "synthetic_demo_only"

    replay = await client.post("/api/v1/data-agent/executions", json=execution_payload)
    assert replay.status_code == 409
    assert replay.json()["detail"]["code"] == "approval_replayed"

    audit = await client.get("/api/v1/audit/verify")
    assert audit.status_code == 200
    assert audit.json()["valid"] is True
    assert audit.json()["events_checked"] >= 3


async def test_unsupported_prompt_never_gets_preview(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/data-agent/drafts",
        json={"prompt": "查询 2025-01-01 到 2025-03-31 各渠道审批通过率"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "unsupported"
    assert response.json()["preview"] is None


async def test_request_validation_does_not_echo_approval_token(client: AsyncClient) -> None:
    submitted_value = "sensitive-input-that-must-never-be-echoed"
    response = await client.post(
        "/api/v1/data-agent/executions",
        json={
            "preview_id": "too-short",
            "approval_token": submitted_value,
            "confirmed": False,
        },
    )
    assert response.status_code == 422
    assert submitted_value not in response.text


async def test_bearer_token_protects_business_endpoints(tmp_path: Path) -> None:
    settings = Settings(
        runtime_dir=tmp_path / "runtime",
        api_token="a-secure-development-token-123456",
        allowed_origins=(),
        preview_ttl_seconds=60,
        query_timeout_ms=1_000,
        max_rows=25,
        max_response_bytes=32_768,
    )
    transport = ASGITransport(app=create_app(settings))
    async with AsyncClient(transport=transport, base_url="http://testclient") as secured:
        assert (await secured.get("/api/v1/health")).status_code == 200
        denied = await secured.get("/api/v1/catalog")
        assert denied.status_code == 401
        allowed = await secured.get(
            "/api/v1/catalog",
            headers={"Authorization": "Bearer a-secure-development-token-123456"},
        )
        assert allowed.status_code == 200


async def test_proxy_headers_require_token_in_loopback_mode(client: AsyncClient) -> None:
    response = await client.get("/api/v1/catalog", headers={"X-Forwarded-For": "203.0.113.8"})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "proxy_requires_token"


async def test_stored_plan_tampering_is_detected(client: AsyncClient, settings: Settings) -> None:
    draft = (await client.post("/api/v1/data-agent/drafts", json={"prompt": VALID_PROMPT})).json()
    preview = draft["preview"]

    connection = sqlite3.connect(settings.app_db_path)
    try:
        plan_json = connection.execute(
            "SELECT plan_json FROM query_previews WHERE preview_id = ?",
            (preview["preview_id"],),
        ).fetchone()[0]
        connection.execute(
            "UPDATE query_previews SET plan_json = ? WHERE preview_id = ?",
            (plan_json.replace('"channel"', '"product_type"'), preview["preview_id"]),
        )
        connection.commit()
    finally:
        connection.close()

    response = await client.post(
        "/api/v1/data-agent/executions",
        json={
            "preview_id": preview["preview_id"],
            "approval_token": preview["approval_token"],
            "confirmed": True,
        },
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "stored_plan_tampered"


async def test_data_operations_fail_closed_when_audit_chain_is_tampered(
    client: AsyncClient, settings: Settings
) -> None:
    first = await client.post(
        "/api/v1/data-agent/drafts",
        json={"prompt": "查询 2025-01-01 到 2025-03-31 各渠道审批通过率"},
    )
    assert first.status_code == 200

    connection = sqlite3.connect(settings.app_db_path)
    try:
        connection.execute("UPDATE audit_events SET status = 'success' WHERE sequence = 1")
        connection.commit()
    finally:
        connection.close()

    blocked = await client.post("/api/v1/data-agent/drafts", json={"prompt": VALID_PROMPT})
    assert blocked.status_code == 503
    assert blocked.json()["detail"]["code"] == "audit_integrity_failed"
