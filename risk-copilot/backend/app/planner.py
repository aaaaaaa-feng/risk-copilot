"""A deliberately narrow deterministic planner for the synthetic v0.1 demo."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

from .models import DateWindow, FilterClause, QueryPlan

PlannerStatus = Literal["plan_ready", "clarification_required", "unsupported", "blocked"]

SUPPORTED_EXAMPLES = (
    "查询 2025-01-01 到 2025-03-31 各渠道申请量和两年严重逾期率",
    "查询 2025-04-01 到 2025-06-30 各利率分层申请量",
    "查询 2025-01-01 到 2025-12-31 24%利率客群按产品类型的申请量和平均月收入",
)

_DATE_PATTERN = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")
_UNSAFE_PATTERN = re.compile(
    r"(?:;|--|/\*|\*/|\b(?:select|insert|update|delete|drop|alter|attach|detach|pragma|"
    r"vacuum|reindex|sqlite_master|load_extension|union)\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class PlannerDecision:
    status: PlannerStatus
    message: str
    questions: tuple[str, ...] = ()
    plan: QueryPlan | None = None


class DemoIntentPlanner:
    """Map a small, published set of Chinese intents to a strict QueryPlan.

    This is not represented as a general natural-language-to-SQL model. Unknown or
    ambiguous input fails closed and never produces executable SQL.
    """

    def plan(self, prompt: str) -> PlannerDecision:
        normalized = " ".join(prompt.strip().split())
        if _UNSAFE_PATTERN.search(normalized):
            return PlannerDecision(
                status="blocked",
                message="输入包含原始 SQL 或危险控制词。v0.1 不接受任意 SQL。",
            )

        if "首逾" in normalized or "FPD" in normalized.upper():
            return PlannerDecision(
                status="unsupported",
                message="合成演示库没有首逾表现窗口，不能把两年严重逾期标签冒充首逾率。",
            )
        if "审批通过率" in normalized or "通过率" in normalized:
            return PlannerDecision(
                status="unsupported",
                message="合成演示库没有审批决策字段，当前不能计算审批通过率。",
            )

        dates = _DATE_PATTERN.findall(normalized)
        if len(dates) != 2:
            return PlannerDecision(
                status="clarification_required",
                message="需要明确且唯一的起止日期，系统不会猜测时间口径。",
                questions=("请按 YYYY-MM-DD 到 YYYY-MM-DD 补充查询时间范围。",),
            )
        try:
            start, end = (date.fromisoformat(value) for value in dates)
            date_window = DateWindow(start=start, end=end)
        except ValueError:
            return PlannerDecision(
                status="clarification_required",
                message="日期无效或范围超过 366 天。",
                questions=("请提供不超过 366 天的有效起止日期。",),
            )

        dimension = self._dimension(normalized)
        if dimension is None:
            return PlannerDecision(
                status="clarification_required",
                message="缺少明确的分组维度。",
                questions=("请确认按渠道、产品类型、利率分层或年龄分组中的哪一项查看。",),
            )

        metric_result = self._metrics(normalized)
        if metric_result is None:
            return PlannerDecision(
                status="clarification_required",
                message="缺少当前支持的明确指标。",
                questions=("请选择申请量、两年严重逾期率或平均月收入。",),
            )
        if metric_result == ():
            return PlannerDecision(
                status="clarification_required",
                message="“逾期率”口径不明确。",
                questions=("请确认是否指合成数据中的“两年严重逾期率”。",),
            )

        filters: list[FilterClause] = []
        tier_match = re.search(r"(?<!\d)(12|18|24)\s*%", normalized)
        if tier_match and dimension != "interest_rate_tier":
            filters.append(
                FilterClause(field="interest_rate_tier", value=f"{tier_match.group(1)}%")
            )

        metrics = list(metric_result)
        order_by = "application_count" if "application_count" in metrics else metrics[0]
        plan = QueryPlan(
            dimensions=[dimension],
            metrics=metrics,
            date_window=date_window,
            filters=filters,
            order_by=order_by,
            order_direction="desc",
        )
        return PlannerDecision(
            status="plan_ready",
            message="已生成受控查询计划。请先核对 SQL、范围和限制，再确认执行。",
            plan=plan,
        )

    @staticmethod
    def _dimension(prompt: str) -> str | None:
        candidates = (
            ("channel", ("按渠道", "各渠道", "渠道分布")),
            ("product_type", ("按产品类型", "各产品类型", "按产品", "各产品")),
            ("interest_rate_tier", ("按利率分层", "各利率分层", "利率分层")),
            ("age_group", ("按年龄分组", "各年龄分组", "年龄分组")),
        )
        for key, phrases in candidates:
            if any(phrase in prompt for phrase in phrases):
                return key
        return None

    @staticmethod
    def _metrics(prompt: str) -> tuple[str, ...] | None:
        metrics: list[str] = []
        if any(word in prompt for word in ("申请量", "申请数量", "申请件数", "样本量")):
            metrics.append("application_count")
        explicit_bad_rate = any(
            word in prompt for word in ("两年严重逾期率", "严重逾期率", "演示坏账率")
        )
        if explicit_bad_rate:
            metrics.append("serious_delinquency_rate")
        elif "逾期率" in prompt or "坏账率" in prompt:
            return ()
        if any(word in prompt for word in ("平均月收入", "月均收入")):
            metrics.append("average_monthly_income")
        return tuple(metrics) if metrics else None
