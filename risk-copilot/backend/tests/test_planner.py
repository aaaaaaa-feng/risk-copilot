from __future__ import annotations

from backend.app.planner import DemoIntentPlanner


def test_supported_prompt_creates_strict_plan() -> None:
    decision = DemoIntentPlanner().plan(
        "查询 2025-01-01 到 2025-03-31 各渠道申请量和两年严重逾期率"
    )

    assert decision.status == "plan_ready"
    assert decision.plan is not None
    assert decision.plan.dimensions == ["channel"]
    assert decision.plan.metrics == ["application_count", "serious_delinquency_rate"]
    assert decision.plan.filters == []


def test_tier_filter_is_structured_not_concatenated() -> None:
    decision = DemoIntentPlanner().plan(
        "查询 2025-01-01 到 2025-12-31 24%利率客群按产品类型的申请量和平均月收入"
    )

    assert decision.plan is not None
    assert decision.plan.filters[0].field == "interest_rate_tier"
    assert decision.plan.filters[0].value == "24%"


def test_missing_dates_requires_clarification() -> None:
    decision = DemoIntentPlanner().plan("查看各渠道申请量")
    assert decision.status == "clarification_required"
    assert decision.plan is None
    assert decision.questions


def test_ambiguous_delinquency_metric_requires_clarification() -> None:
    decision = DemoIntentPlanner().plan("查询 2025-01-01 到 2025-03-31 各渠道逾期率")
    assert decision.status == "clarification_required"
    assert "口径" in decision.message


def test_missing_business_field_is_reported_as_unsupported() -> None:
    decision = DemoIntentPlanner().plan("查询 2025-01-01 到 2025-03-31 各渠道审批通过率")
    assert decision.status == "unsupported"
    assert "没有审批决策字段" in decision.message


def test_raw_sql_and_control_tokens_are_blocked() -> None:
    for prompt in (
        "SELECT * FROM loan_applications",
        "查询 2025-01-01 到 2025-03-31 各渠道申请量; DROP TABLE x",
        "查询 sqlite_master",
    ):
        decision = DemoIntentPlanner().plan(prompt)
        assert decision.status == "blocked"
        assert decision.plan is None


def test_bad_date_order_is_rejected() -> None:
    decision = DemoIntentPlanner().plan("查询 2025-12-31 到 2025-01-01 各渠道申请量")
    assert decision.status == "clarification_required"
