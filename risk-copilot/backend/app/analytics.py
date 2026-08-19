"""Deterministic analytics templates for the synthetic local demo."""

from __future__ import annotations

import hashlib
import json
import math
import time
from datetime import timedelta
from pathlib import Path

from .datasets import connect_readonly, file_sha256
from .models import (
    AnalyticsRunRequest,
    AnalyticsRunResponse,
    AnalyticsTemplate,
    AssetQualityPoint,
    AssetQualityResult,
    AssetQualitySegment,
    ExperimentGroup,
    ExperimentResult,
    RateEstimate,
)

ASSET_QUALITY_VERSION = "asset-quality-v1"
AB_EXPERIMENT_VERSION = "ab-experiment-v1"

ANALYTICS_TEMPLATES = (
    AnalyticsTemplate(
        template_id="asset_quality",
        title="资产质量监控",
        description="按月与客群维度计算样本量、两年严重逾期率、Wilson 区间和异常标记。",
        methodology_version=ASSET_QUALITY_VERSION,
        supported_dimensions=["channel", "product_type", "interest_rate_tier", "age_group"],
        limitations=[
            "演示标签是合成的两年严重逾期标识，不是 FPD、Vintage 或真实不良率。",
            "异常规则只用于提示复核，不构成策略调整建议。",
        ],
    ),
    AnalyticsTemplate(
        template_id="ab_experiment",
        title="A/B 实验方法演示",
        description="用确定性奇偶分组演示双样本率差、置信区间、显著性和 MDE。",
        methodology_version=AB_EXPERIMENT_VERSION,
        supported_dimensions=[],
        limitations=[
            "奇偶分组不是一次真实业务随机实验，不能解释为处理效应。",
            "仅有一个主指标，不涉及多重检验或中途停止。",
        ],
    ),
)

_DIMENSION_COLUMNS = {
    "channel": "channel",
    "product_type": "product_type",
    "interest_rate_tier": "interest_rate_tier",
    "age_group": "age_group",
}


class AnalyticsError(ValueError):
    def __init__(self, reason_code: str, safe_message: str) -> None:
        super().__init__(safe_message)
        self.reason_code = reason_code
        self.safe_message = safe_message


def _rate_estimate(sample_size: int, positive_count: int) -> RateEstimate:
    if sample_size <= 0:
        return RateEstimate(sample_size=0, positive_count=0, rate=0.0, ci_low=0.0, ci_high=0.0)
    rate = positive_count / sample_size
    z = 1.959963984540054
    denominator = 1 + z * z / sample_size
    center = (rate + z * z / (2 * sample_size)) / denominator
    margin = (
        z * math.sqrt(rate * (1 - rate) / sample_size + z * z / (4 * sample_size**2)) / denominator
    )
    return RateEstimate(
        sample_size=sample_size,
        positive_count=positive_count,
        rate=round(rate, 6),
        ci_low=round(max(0.0, center - margin), 6),
        ci_high=round(min(1.0, center + margin), 6),
    )


class AnalyticsService:
    """Run versioned templates; no natural-language output determines a number."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path.resolve(strict=True)
        self.data_hash = file_sha256(self.database_path)

    def run(self, request: AnalyticsRunRequest) -> AnalyticsRunResponse:
        started = time.monotonic()
        if request.template_id == "asset_quality":
            title = "资产质量监控"
            version = ASSET_QUALITY_VERSION
            asset_quality, sample_size, findings = self._asset_quality(request)
            experiment = None
            limitations = list(ANALYTICS_TEMPLATES[0].limitations)
        else:
            title = "A/B 实验方法演示"
            version = AB_EXPERIMENT_VERSION
            experiment, sample_size, findings = self._ab_experiment(request)
            asset_quality = None
            limitations = list(ANALYTICS_TEMPLATES[1].limitations)

        canonical = json.dumps(
            request.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        analysis_hash = hashlib.sha256(
            f"{self.data_hash}\n{version}\n{canonical}".encode()
        ).hexdigest()
        duration_ms = max(0, round((time.monotonic() - started) * 1_000))
        return AnalyticsRunResponse(
            run_id=f"ana_{analysis_hash[:16]}",
            template_id=request.template_id,
            title=title,
            methodology_version=version,
            data_hash=self.data_hash,
            analysis_hash=analysis_hash,
            sample_size=sample_size,
            duration_ms=duration_ms,
            findings=findings,
            limitations=limitations,
            asset_quality=asset_quality,
            experiment=experiment,
        )

    def _asset_quality(
        self, request: AnalyticsRunRequest
    ) -> tuple[AssetQualityResult, int, list[str]]:
        column = _DIMENSION_COLUMNS[request.dimension]
        end_exclusive = request.date_window.end + timedelta(days=1)
        connection = connect_readonly(self.database_path)
        try:
            raw_rows = connection.execute(
                """
                SELECT
                    substr(application_date, 1, 7) AS period,
                    channel,
                    product_type,
                    interest_rate_tier,
                    age_group,
                    serious_dlqin_2yrs
                FROM loan_applications
                WHERE application_date >= ? AND application_date < ?
                ORDER BY application_date ASC, id ASC
                """,
                (request.date_window.start.isoformat(), end_exclusive.isoformat()),
            ).fetchall()
        finally:
            connection.close()
        if not raw_rows:
            raise AnalyticsError("analysis_window_empty", "所选时间范围内没有合成演示样本。")

        grouped: dict[tuple[str, str], list[int]] = {}
        for row in raw_rows:
            key = (str(row["period"]), str(row[column]))
            bucket = grouped.setdefault(key, [0, 0])
            bucket[0] += 1
            bucket[1] += int(row["serious_dlqin_2yrs"])
        rows = [
            {
                "period": period,
                "segment": segment,
                "sample_size": values[0],
                "positive_count": values[1],
            }
            for (period, segment), values in sorted(grouped.items())
        ]

        total = sum(int(row["sample_size"]) for row in rows)
        positives = sum(int(row["positive_count"]) for row in rows)
        overall = _rate_estimate(total, positives)
        baseline = overall.rate
        timeline: list[AssetQualityPoint] = []
        segment_totals: dict[str, list[int]] = {}
        for row in rows:
            sample_size = int(row["sample_size"])
            positive_count = int(row["positive_count"])
            estimate = _rate_estimate(sample_size, positive_count)
            threshold = max(
                0.03,
                2 * math.sqrt(max(baseline * (1 - baseline), 0.000001) / sample_size),
            )
            anomaly = sample_size >= 30 and abs(estimate.rate - baseline) > threshold
            segment = str(row["segment"])
            timeline.append(
                AssetQualityPoint(
                    period=str(row["period"]),
                    segment=segment,
                    estimate=estimate,
                    anomaly=anomaly,
                )
            )
            bucket = segment_totals.setdefault(segment, [0, 0])
            bucket[0] += sample_size
            bucket[1] += positive_count

        segments = sorted(
            (
                AssetQualitySegment(segment=segment, estimate=_rate_estimate(values[0], values[1]))
                for segment, values in segment_totals.items()
            ),
            key=lambda item: (-item.estimate.rate, item.segment),
        )
        anomaly_count = sum(point.anomaly for point in timeline)
        highest = segments[0]
        findings = [
            f"窗口内共有 {total} 条合成样本，两年严重逾期率为 {overall.rate:.2%}。",
            f"{highest.segment} 的分层率最高，为 {highest.estimate.rate:.2%}；这只是合成数据描述。",
            (
                f"规则标记 {anomaly_count} 个“月份 × 分层”组合，需要人工核对样本量和生成逻辑。"
                if anomaly_count
                else "当前阈值下没有标记异常组合；这不等于真实资产质量稳定。"
            ),
        ]
        return (
            AssetQualityResult(
                overall=overall,
                timeline=timeline,
                segments=segments,
                anomaly_rule="n >= 30 且分层率偏离整体率超过 max(3pct, 2×标准误)",
            ),
            total,
            findings,
        )

    def _ab_experiment(
        self, request: AnalyticsRunRequest
    ) -> tuple[ExperimentResult, int, list[str]]:
        end_exclusive = request.date_window.end + timedelta(days=1)
        connection = connect_readonly(self.database_path)
        try:
            rows = connection.execute(
                """
                SELECT
                    CASE WHEN id % 2 = 0 THEN 'treatment' ELSE 'control' END AS group_key,
                    COUNT(*) AS sample_size,
                    SUM(serious_dlqin_2yrs) AS positive_count
                FROM loan_applications
                WHERE application_date >= ? AND application_date < ?
                GROUP BY group_key
                ORDER BY group_key ASC
                """,
                (request.date_window.start.isoformat(), end_exclusive.isoformat()),
            ).fetchall()
        finally:
            connection.close()
        if len(rows) != 2:
            raise AnalyticsError(
                "experiment_window_insufficient",
                "所选时间范围无法形成两个演示组，请扩大时间窗口。",
            )

        by_group = {str(row["group_key"]): row for row in rows}
        control_row = by_group["control"]
        treatment_row = by_group["treatment"]
        control = _rate_estimate(
            int(control_row["sample_size"]), int(control_row["positive_count"])
        )
        treatment = _rate_estimate(
            int(treatment_row["sample_size"]), int(treatment_row["positive_count"])
        )
        difference = treatment.rate - control.rate
        pooled_positive = treatment.positive_count + control.positive_count
        total = treatment.sample_size + control.sample_size
        pooled_rate = pooled_positive / total
        standard_error = math.sqrt(
            pooled_rate * (1 - pooled_rate) * (1 / treatment.sample_size + 1 / control.sample_size)
        )
        z_statistic = difference / standard_error if standard_error else 0.0
        p_value = math.erfc(abs(z_statistic) / math.sqrt(2))
        unpooled_se = math.sqrt(
            treatment.rate * (1 - treatment.rate) / treatment.sample_size
            + control.rate * (1 - control.rate) / control.sample_size
        )
        margin = 1.959963984540054 * unpooled_se
        mde = (1.959963984540054 + 0.8416212335729143) * standard_error
        relative = difference / control.rate if control.rate else None
        significant = p_value < 0.05
        findings = [
            f"处理演示组与对照演示组的绝对率差为 {difference:+.2%}。",
            (
                f"双侧检验 p={p_value:.3f}，在 5% 阈值下出现统计差异；仍不能作因果解释。"
                if significant
                else f"双侧检验 p={p_value:.3f}，在 5% 阈值下未发现统计差异。"
            ),
            f"当前样本量下估计 80% 功效可识别的最小绝对差约为 {mde:.2%}。",
        ]
        return (
            ExperimentResult(
                groups=[
                    ExperimentGroup(group="control", label="对照演示组", estimate=control),
                    ExperimentGroup(group="treatment", label="处理演示组", estimate=treatment),
                ],
                absolute_difference=round(difference, 6),
                relative_difference=round(relative, 6) if relative is not None else None,
                difference_ci_low=round(difference - margin, 6),
                difference_ci_high=round(difference + margin, 6),
                z_statistic=round(z_statistic, 6),
                p_value=round(p_value, 6),
                significant_at_5pct=significant,
                estimated_mde_80pct=round(mde, 6),
                randomization_unit="synthetic_application_id",
                assignment_rule="id 奇数=对照演示组，偶数=处理演示组（方法演示，不是真实随机化）",
                primary_metric="serious_dlqin_2yrs rate",
            ),
            total,
            findings,
        )
