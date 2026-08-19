from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


async def test_capabilities_and_public_settings_are_truthful(client: AsyncClient) -> None:
    capabilities = await client.get("/api/v1/capabilities")
    assert capabilities.status_code == 200
    body = capabilities.json()
    assert body["data_agent"]["status"] == "implemented_demo"
    assert body["analytics_agent"]["interactive"] is True
    assert body["model_agent"]["interactive"] is True
    assert body["external_llm"]["status"] == "disabled"
    assert body["production_database"]["status"] == "not_supported"

    settings = await client.get("/api/v1/settings/public")
    assert settings.status_code == 200
    payload = settings.json()
    assert payload["deployment_mode"] == "single_user_local"
    assert payload["database_readonly"] is True
    assert payload["external_llm_enabled"] is False
    assert payload["secrets_persisted"] is False
    assert payload["editable_fields"] == []


async def test_dataset_overview_is_hashed_profiled_and_masked(client: AsyncClient) -> None:
    response = await client.get("/api/v1/datasets/overview")
    assert response.status_code == 200
    body = response.json()
    assert body["dataset_id"] == "synthetic_credit_v1"
    assert body["classification"] == "synthetic_demo_only"
    assert len(body["data_hash"]) == 64
    assert body["profile"]["row_count"] == 1_440
    assert body["profile"]["date_start"] == "2025-01-01"
    assert body["profile"]["date_end"] == "2025-12-31"
    assert body["profile"]["missing_cells"] == 0
    assert sum(item["count"] for item in body["distributions"]["channel"]) == 1_440
    preview = body["preview_rows"][0]
    assert preview["customer_name"].endswith("**")
    assert "****" in preview["phone"]
    assert preview["email"].endswith("@example.invalid")
    assert "13800000001" not in response.text


async def test_asset_quality_template_runs_deterministically(client: AsyncClient) -> None:
    payload = {
        "template_id": "asset_quality",
        "date_window": {"start": "2025-01-01", "end": "2025-12-31"},
        "dimension": "interest_rate_tier",
    }
    first = await client.post("/api/v1/analytics-agent/runs", json=payload)
    second = await client.post("/api/v1/analytics-agent/runs", json=payload)
    assert first.status_code == 200
    assert second.status_code == 200
    body = first.json()
    assert body["status"] == "completed_demo"
    assert body["sample_size"] == 1_440
    assert body["analysis_hash"] == second.json()["analysis_hash"]
    assert body["run_id"] == second.json()["run_id"]
    assert len(body["asset_quality"]["timeline"]) == 36
    assert len(body["asset_quality"]["segments"]) == 3
    assert body["experiment"] is None
    assert body["human_review_required"] is True
    assert len(body["findings"]) == 3
    assert "合成" in body["findings"][0]


async def test_ab_template_reports_method_demo_not_causal_effect(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/analytics-agent/runs",
        json={
            "template_id": "ab_experiment",
            "date_window": {"start": "2025-01-01", "end": "2025-12-31"},
            "dimension": "channel",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["asset_quality"] is None
    experiment = body["experiment"]
    assert sum(group["estimate"]["sample_size"] for group in experiment["groups"]) == 1_440
    assert 0 <= experiment["p_value"] <= 1
    assert "方法演示" in experiment["assignment_rule"]
    assert experiment["primary_metric"] == "serious_dlqin_2yrs rate"


async def test_analytics_empty_window_is_safely_blocked_and_audited(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/analytics-agent/runs",
        json={
            "template_id": "asset_quality",
            "date_window": {"start": "2024-01-01", "end": "2024-03-31"},
            "dimension": "channel",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "analysis_window_empty"

    events = (await client.get("/api/v1/audit/events?limit=10")).json()
    assert events["integrity"]["valid"] is True
    assert events["events"][0]["action"] == "analytics_agent.run"
    assert events["events"][0]["status"] == "blocked"
    assert "event_hash" not in events["events"][0]


async def test_model_requires_frozen_spec_and_returns_draft_json(client: AsyncClient) -> None:
    spec_response = await client.get("/api/v1/model-agent/spec")
    assert spec_response.status_code == 200
    spec = spec_response.json()
    assert spec["algorithm"] == "logistic_regression_woe"
    assert len(spec["required_confirmations"]) == 7
    assert len(spec["spec_hash"]) == 64

    stale = await client.post(
        "/api/v1/model-agent/runs",
        json={
            "spec_hash": "0" * 64,
            "confirmations": spec["required_confirmations"],
        },
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "model_spec_changed"

    response = await client.post(
        "/api/v1/model-agent/runs",
        json={
            "spec_hash": spec["spec_hash"],
            "confirmations": spec["required_confirmations"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "draft_report"
    assert body["human_approved"] is False
    assert body["production_ready"] is False
    assert sum(split["sample_size"] for split in body["splits"]) == 1_440
    assert {split["split"] for split in body["splits"]} == {"train", "validation", "oot"}
    assert all(0 <= split["auc"] <= 1 for split in body["splits"])
    assert all(0 <= split["ks"] <= 1 for split in body["splits"])
    assert len(body["features"]) == 5
    assert len(body["threshold_scenarios"]) == 3
    assert body["export_artifact"]["artifact_format"] == "risk_copilot_scorecard_json_v1"
    assert body["export_artifact"]["production_ready"] is False
    assert ".pkl" not in response.text
    assert "joblib" not in response.text
    assert any(check["status"] == "needs_human_review" for check in body["governance_checks"])

    audit = await client.get("/api/v1/audit/events?limit=20")
    assert audit.status_code == 200
    actions = [event["action"] for event in audit.json()["events"]]
    assert "model_agent.run" in actions
