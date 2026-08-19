"""Reproducible WOE logistic-regression demo with explicit governance gates."""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .datasets import connect_readonly, file_sha256
from .models import (
    ConfusionMatrix,
    FeatureAssessment,
    ModelGateKey,
    ModelGovernanceCheck,
    ModelRunRequest,
    ModelRunResponse,
    ModelSpecResponse,
    ModelSplitMetrics,
    ThresholdScenario,
)

MODEL_VERSION = "woe-logistic-scorecard-v1"
REQUIRED_CONFIRMATIONS: tuple[ModelGateKey, ...] = (
    "sample",
    "target",
    "leakage",
    "oot",
    "stability",
    "calibration",
    "delivery",
)

_FEATURES = (
    ("age_group", "年龄分组"),
    ("income_group", "月收入分组"),
    ("interest_rate_tier", "利率分层"),
    ("channel", "渠道"),
    ("product_type", "产品类型"),
)

_CATEGORIES = {
    "age_group": ("22-30", "31-40", "41-50", "51-60", "60+"),
    "income_group": ("<6k", "6k-10k", "10k-15k", "15k+"),
    "interest_rate_tier": ("12%", "18%", "24%"),
    "channel": ("APP", "Web", "小程序", "线下"),
    "product_type": ("现金贷", "消费分期", "信用卡"),
}


class ModelGovernanceError(ValueError):
    def __init__(self, reason_code: str, safe_message: str) -> None:
        super().__init__(safe_message)
        self.reason_code = reason_code
        self.safe_message = safe_message


@dataclass(frozen=True, slots=True)
class ModelRecord:
    application_date: str
    age_group: str
    monthly_income: float
    interest_rate_tier: str
    channel: str
    product_type: str
    target: int

    def bin_for(self, feature: str) -> str:
        if feature == "income_group":
            if self.monthly_income < 6_000:
                return "<6k"
            if self.monthly_income < 10_000:
                return "6k-10k"
            if self.monthly_income < 15_000:
                return "10k-15k"
            return "15k+"
        return str(getattr(self, feature))


def _safe_probability(logit: float) -> float:
    if logit >= 0:
        value = math.exp(-min(logit, 700))
        return 1 / (1 + value)
    value = math.exp(max(logit, -700))
    return value / (1 + value)


def _quantile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _auc(targets: list[int], scores: list[float]) -> float:
    positives = sum(targets)
    negatives = len(targets) - positives
    if positives == 0 or negatives == 0:
        return 0.5
    ranked = sorted(zip(scores, targets, strict=True), key=lambda item: item[0])
    positive_rank_sum = 0.0
    index = 0
    while index < len(ranked):
        end = index + 1
        while end < len(ranked) and ranked[end][0] == ranked[index][0]:
            end += 1
        average_rank = (index + 1 + end) / 2
        positive_rank_sum += average_rank * sum(item[1] for item in ranked[index:end])
        index = end
    return (positive_rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def _ks(targets: list[int], scores: list[float]) -> float:
    positives = sum(targets)
    negatives = len(targets) - positives
    if positives == 0 or negatives == 0:
        return 0.0
    cumulative_positive = 0
    cumulative_negative = 0
    maximum = 0.0
    for _score, target in sorted(
        zip(scores, targets, strict=True), key=lambda item: item[0], reverse=True
    ):
        cumulative_positive += target
        cumulative_negative += 1 - target
        maximum = max(
            maximum,
            abs(cumulative_positive / positives - cumulative_negative / negatives),
        )
    return maximum


def _split_metrics(split: str, targets: list[int], scores: list[float]) -> ModelSplitMetrics:
    epsilon = 1e-12
    clipped = [min(1 - epsilon, max(epsilon, score)) for score in scores]
    log_loss = -sum(
        target * math.log(score) + (1 - target) * math.log(1 - score)
        for target, score in zip(targets, clipped, strict=True)
    ) / len(targets)
    brier = sum((score - target) ** 2 for target, score in zip(targets, scores, strict=True)) / len(
        targets
    )
    return ModelSplitMetrics(
        split=split,
        sample_size=len(targets),
        positive_count=sum(targets),
        positive_rate=round(sum(targets) / len(targets), 6),
        auc=round(_auc(targets, scores), 6),
        ks=round(_ks(targets, scores), 6),
        brier_score=round(brier, 6),
        log_loss=round(log_loss, 6),
    )


class ModelService:
    """Train a small, deterministic local model on immutable synthetic data."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path.resolve(strict=True)
        self.dataset_hash = file_sha256(self.database_path)
        self._spec_payload = {
            "spec_id": "synthetic_lr_scorecard_v1",
            "dataset_id": "synthetic_credit_v1",
            "dataset_hash": self.dataset_hash,
            "algorithm": "logistic_regression_woe",
            "target": "serious_dlqin_2yrs",
            "observation_period": "2025-01-01..2025-12-31",
            "train_window": "2025-01-01..2025-08-31",
            "validation_window": "2025-09-01..2025-10-31",
            "oot_window": "2025-11-01..2025-12-31",
            "feature_set": [key for key, _label in _FEATURES],
            "excluded_fields": [
                "id",
                "application_date",
                "customer_name",
                "phone",
                "email",
                "serious_dlqin_2yrs",
            ],
            "model_version": MODEL_VERSION,
        }
        self.spec_hash = hashlib.sha256(
            json.dumps(
                self._spec_payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()

    def spec(self) -> ModelSpecResponse:
        return ModelSpecResponse(
            spec_hash=self.spec_hash,
            dataset_hash=self.dataset_hash,
            observation_period=str(self._spec_payload["observation_period"]),
            train_window=str(self._spec_payload["train_window"]),
            validation_window=str(self._spec_payload["validation_window"]),
            oot_window=str(self._spec_payload["oot_window"]),
            feature_set=list(self._spec_payload["feature_set"]),
            excluded_fields=list(self._spec_payload["excluded_fields"]),
            required_confirmations=list(REQUIRED_CONFIRMATIONS),
            notices=[
                "标签、样本和业务字段均为合成演示，不代表真实贷前模型。",
                "模型结果固定为 draft_report；人工批准与生产上线在当前版本中不可用。",
                "导出仅为 JSON 规则草稿，不生成或加载 pickle/joblib。",
            ],
        )

    def run(self, request: ModelRunRequest) -> ModelRunResponse:
        if request.spec_hash != self.spec_hash:
            raise ModelGovernanceError(
                "model_spec_changed", "模型规格已变化，请重新查看并确认样本定义。"
            )
        if set(request.confirmations) != set(REQUIRED_CONFIRMATIONS):
            raise ModelGovernanceError(
                "model_gates_incomplete", "七项建模门禁必须逐项确认后才能运行演示。"
            )

        started = time.monotonic()
        records = self._records()
        train = [record for record in records if record.application_date <= "2025-08-31"]
        validation = [
            record for record in records if "2025-09-01" <= record.application_date <= "2025-10-31"
        ]
        oot = [record for record in records if record.application_date >= "2025-11-01"]
        if min(len(train), len(validation), len(oot)) == 0:
            raise ModelGovernanceError(
                "model_split_empty", "时间切分后存在空样本，模型演示已停止。"
            )

        woe_maps, information_values = self._woe_maps(train)
        train_x, train_y = self._matrix(train, woe_maps)
        validation_x, validation_y = self._matrix(validation, woe_maps)
        oot_x, oot_y = self._matrix(oot, woe_maps)
        intercept, coefficients = self._train_logistic(train_x, train_y)
        train_scores = self._predict(train_x, intercept, coefficients)
        validation_scores = self._predict(validation_x, intercept, coefficients)
        oot_scores = self._predict(oot_x, intercept, coefficients)

        split_metrics = [
            _split_metrics("train", train_y, train_scores),
            _split_metrics("validation", validation_y, validation_scores),
            _split_metrics("oot", oot_y, oot_scores),
        ]
        psi = self._psi(train_scores, oot_scores)
        threshold = self._best_threshold(validation_y, validation_scores)
        confusion = self._confusion(oot_y, oot_scores, threshold)
        scenarios = self._threshold_scenarios(oot_y, oot_scores)
        feature_assessments = self._feature_assessments(information_values, coefficients)
        scorecard = self._scorecard(intercept, coefficients, woe_maps, scenarios)

        artifact_core: dict[str, Any] = {
            "artifact_format": "risk_copilot_scorecard_json_v1",
            "model_version": MODEL_VERSION,
            "spec_hash": self.spec_hash,
            "dataset_hash": self.dataset_hash,
            "target": "serious_dlqin_2yrs",
            "features": [key for key, _label in _FEATURES],
            "intercept": round(intercept, 10),
            "coefficients": {
                key: round(value, 10)
                for (key, _label), value in zip(_FEATURES, coefficients, strict=True)
            },
            "woe_maps": {
                feature: {key: round(value, 10) for key, value in mapping.items()}
                for feature, mapping in woe_maps.items()
            },
            "scorecard": scorecard,
            "threshold_scenarios": [item.model_dump(mode="json") for item in scenarios],
            "production_ready": False,
            "human_approved": False,
            "notice": "Synthetic deterministic demo only. Human validation is required.",
        }
        artifact_hash = hashlib.sha256(
            json.dumps(
                artifact_core,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        run_id = f"mdl_{artifact_hash[:16]}"
        export_artifact = {"run_id": run_id, "artifact_hash": artifact_hash, **artifact_core}

        oot_metrics = split_metrics[-1]
        strongest = max(feature_assessments, key=lambda item: item.information_value)
        findings = [
            (
                f"合成 OOT 样本 AUC={oot_metrics.auc:.3f}、KS={oot_metrics.ks:.3f}；"
                "这是可复现实验结果，不是生产模型效果。"
            ),
            f"Train→OOT 预测分布 PSI={psi:.3f}，需要结合样本生成逻辑由人复核。",
            (
                f"IV 最高的演示特征是“{strongest.label}”（IV={strongest.information_value:.3f}）；"
                "IV 仅作筛选证据，不能单独证明因果或合规性。"
            ),
        ]
        duration_ms = max(0, round((time.monotonic() - started) * 1_000))
        return ModelRunResponse(
            run_id=run_id,
            spec_hash=self.spec_hash,
            dataset_hash=self.dataset_hash,
            model_version=MODEL_VERSION,
            duration_ms=duration_ms,
            splits=split_metrics,
            features=feature_assessments,
            psi_train_to_oot=round(psi, 6),
            confusion_matrix_oot=confusion,
            threshold_scenarios=scenarios,
            scorecard=scorecard,
            export_artifact=export_artifact,
            governance_checks=self._governance_checks(psi),
            findings=findings,
            limitations=[
                "数据和业务标签全部为固定种子合成，不可外推真实客群。",
                "拒绝样本、样本偏差、公平性、业务成本与监管要求未评估。",
                "模型未做生产校准、监控、独立验证或人工签署。",
                "阈值是候选情景，不会写入任何决策系统。",
            ],
        )

    def _records(self) -> list[ModelRecord]:
        connection = connect_readonly(self.database_path)
        try:
            rows = connection.execute(
                """
                SELECT application_date, age_group, monthly_income, interest_rate_tier,
                       channel, product_type, serious_dlqin_2yrs
                FROM loan_applications
                ORDER BY application_date ASC, id ASC
                """
            ).fetchall()
        finally:
            connection.close()
        return [
            ModelRecord(
                application_date=str(row["application_date"]),
                age_group=str(row["age_group"]),
                monthly_income=float(row["monthly_income"]),
                interest_rate_tier=str(row["interest_rate_tier"]),
                channel=str(row["channel"]),
                product_type=str(row["product_type"]),
                target=int(row["serious_dlqin_2yrs"]),
            )
            for row in rows
        ]

    @staticmethod
    def _woe_maps(
        records: list[ModelRecord],
    ) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
        total_bad = sum(record.target for record in records)
        total_good = len(records) - total_bad
        if total_bad == 0 or total_good == 0:
            raise ModelGovernanceError(
                "model_target_invalid", "训练样本的目标变量必须同时包含 0 和 1。"
            )
        maps: dict[str, dict[str, float]] = {}
        ivs: dict[str, float] = {}
        for feature, _label in _FEATURES:
            categories = _CATEGORIES[feature]
            counts = {category: [0, 0] for category in categories}
            for record in records:
                category = record.bin_for(feature)
                bucket = counts.get(category)
                if bucket is None:
                    raise ModelGovernanceError(
                        "model_category_unknown", "训练样本出现未版本化的类别。"
                    )
                bucket[record.target] += 1
            smoothing = 0.5
            good_denominator = total_good + smoothing * len(categories)
            bad_denominator = total_bad + smoothing * len(categories)
            mapping: dict[str, float] = {}
            information_value = 0.0
            for category in categories:
                good, bad = counts[category]
                good_share = (good + smoothing) / good_denominator
                bad_share = (bad + smoothing) / bad_denominator
                woe = math.log(good_share / bad_share)
                mapping[category] = woe
                information_value += (good_share - bad_share) * woe
            maps[feature] = mapping
            ivs[feature] = information_value
        return maps, ivs

    @staticmethod
    def _matrix(
        records: list[ModelRecord], woe_maps: dict[str, dict[str, float]]
    ) -> tuple[list[list[float]], list[int]]:
        matrix = [
            [woe_maps[feature][record.bin_for(feature)] for feature, _label in _FEATURES]
            for record in records
        ]
        return matrix, [record.target for record in records]

    @staticmethod
    def _train_logistic(matrix: list[list[float]], targets: list[int]) -> tuple[float, list[float]]:
        positive_rate = min(0.999, max(0.001, sum(targets) / len(targets)))
        intercept = math.log(positive_rate / (1 - positive_rate))
        coefficients = [0.0] * len(matrix[0])
        l2 = 0.02
        for iteration in range(1_200):
            intercept_gradient = 0.0
            gradients = [0.0] * len(coefficients)
            for row, target in zip(matrix, targets, strict=True):
                probability = _safe_probability(
                    intercept
                    + sum(value * weight for value, weight in zip(row, coefficients, strict=True))
                )
                error = probability - target
                intercept_gradient += error
                for index, value in enumerate(row):
                    gradients[index] += error * value
            intercept_gradient /= len(matrix)
            gradients = [
                gradient / len(matrix) + l2 * coefficients[index]
                for index, gradient in enumerate(gradients)
            ]
            learning_rate = 0.16 / (1 + iteration / 600)
            intercept -= learning_rate * intercept_gradient
            coefficients = [
                value - learning_rate * gradients[index] for index, value in enumerate(coefficients)
            ]
            if max(abs(intercept_gradient), *(abs(item) for item in gradients)) < 1e-8:
                break
        return intercept, coefficients

    @staticmethod
    def _predict(
        matrix: list[list[float]], intercept: float, coefficients: list[float]
    ) -> list[float]:
        return [
            _safe_probability(
                intercept
                + sum(value * weight for value, weight in zip(row, coefficients, strict=True))
            )
            for row in matrix
        ]

    @staticmethod
    def _psi(reference: list[float], current: list[float]) -> float:
        boundaries = [_quantile(reference, index / 10) for index in range(1, 10)]

        def counts(values: list[float]) -> list[int]:
            result = [0] * 10
            for value in values:
                bucket = sum(value > boundary for boundary in boundaries)
                result[min(bucket, 9)] += 1
            return result

        reference_counts = counts(reference)
        current_counts = counts(current)
        epsilon = 0.0001
        psi = 0.0
        for old, new in zip(reference_counts, current_counts, strict=True):
            old_share = max(epsilon, old / len(reference))
            new_share = max(epsilon, new / len(current))
            psi += (new_share - old_share) * math.log(new_share / old_share)
        return psi

    @staticmethod
    def _best_threshold(targets: list[int], scores: list[float]) -> float:
        positives = sum(targets)
        negatives = len(targets) - positives
        cumulative_positive = 0
        cumulative_negative = 0
        best_difference = -1.0
        best_threshold = 0.5
        for score, target in sorted(
            zip(scores, targets, strict=True), key=lambda item: item[0], reverse=True
        ):
            cumulative_positive += target
            cumulative_negative += 1 - target
            difference = cumulative_positive / positives - cumulative_negative / negatives
            if difference > best_difference:
                best_difference = difference
                best_threshold = score
        return best_threshold

    @staticmethod
    def _confusion(targets: list[int], scores: list[float], threshold: float) -> ConfusionMatrix:
        true_positive = false_positive = true_negative = false_negative = 0
        for target, score in zip(targets, scores, strict=True):
            predicted = int(score >= threshold)
            if predicted and target:
                true_positive += 1
            elif predicted:
                false_positive += 1
            elif target:
                false_negative += 1
            else:
                true_negative += 1
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else 0
        )
        specificity = (
            true_negative / (true_negative + false_positive)
            if true_negative + false_positive
            else 0
        )
        return ConfusionMatrix(
            threshold=round(threshold, 6),
            true_positive=true_positive,
            false_positive=false_positive,
            true_negative=true_negative,
            false_negative=false_negative,
            precision=round(precision, 6),
            recall=round(recall, 6),
            specificity=round(specificity, 6),
        )

    @staticmethod
    def _threshold_scenarios(targets: list[int], scores: list[float]) -> list[ThresholdScenario]:
        definitions = (
            ("conservative", "审慎", 0.70, 0.85),
            ("balanced", "均衡", 0.80, 0.90),
            ("growth", "增长", 0.90, 0.95),
        )
        result: list[ThresholdScenario] = []
        for key, label, approve_quantile, review_quantile in definitions:
            approve = _quantile(scores, approve_quantile)
            review = _quantile(scores, review_quantile)
            approved_indexes = [index for index, score in enumerate(scores) if score <= approve]
            review_count = sum(approve < score <= review for score in scores)
            approved_bad = sum(targets[index] for index in approved_indexes)
            result.append(
                ThresholdScenario(
                    scenario=key,
                    label=label,
                    approve_max_probability=round(approve, 6),
                    review_max_probability=round(review, 6),
                    approval_rate=round(len(approved_indexes) / len(scores), 6),
                    review_rate=round(review_count / len(scores), 6),
                    rejection_rate=round(
                        (len(scores) - len(approved_indexes) - review_count) / len(scores), 6
                    ),
                    approved_positive_rate=round(
                        approved_bad / len(approved_indexes) if approved_indexes else 0.0, 6
                    ),
                )
            )
        return result

    @staticmethod
    def _feature_assessments(
        information_values: dict[str, float], coefficients: list[float]
    ) -> list[FeatureAssessment]:
        result = []
        for (feature, label), coefficient in zip(_FEATURES, coefficients, strict=True):
            if coefficient > 1e-8:
                direction = "higher_woe_increases_risk"
            elif coefficient < -1e-8:
                direction = "higher_woe_reduces_risk"
            else:
                direction = "neutral"
            result.append(
                FeatureAssessment(
                    feature=feature,
                    label=label,
                    information_value=round(information_values[feature], 6),
                    coefficient=round(coefficient, 6),
                    direction=direction,
                    bin_count=len(_CATEGORIES[feature]),
                )
            )
        return sorted(result, key=lambda item: (-item.information_value, item.feature))

    @staticmethod
    def _scorecard(
        intercept: float,
        coefficients: list[float],
        woe_maps: dict[str, dict[str, float]],
        scenarios: list[ThresholdScenario],
    ) -> dict[str, Any]:
        base_score = 600
        points_to_double_odds = 50
        base_good_to_bad_odds = 20
        factor = points_to_double_odds / math.log(2)
        base_bad_log_odds = math.log(1 / base_good_to_bad_odds)
        offset = base_score + factor * base_bad_log_odds
        base_points = offset - factor * intercept
        bin_points: dict[str, dict[str, float]] = {}
        for (feature, _label), coefficient in zip(_FEATURES, coefficients, strict=True):
            bin_points[feature] = {
                category: round(-factor * coefficient * woe, 2)
                for category, woe in woe_maps[feature].items()
            }
        probability_to_score = {
            scenario.scenario: round(
                offset
                - factor
                * math.log(
                    scenario.approve_max_probability / (1 - scenario.approve_max_probability)
                ),
                2,
            )
            for scenario in scenarios
        }
        return {
            "base_score": base_score,
            "points_to_double_odds": points_to_double_odds,
            "base_good_to_bad_odds": base_good_to_bad_odds,
            "base_points": round(base_points, 2),
            "bin_points": bin_points,
            "approve_score_thresholds": probability_to_score,
            "score_direction": "higher_score_lower_estimated_risk",
            "notice": "Draft synthetic score mapping; not a production scorecard.",
        }

    @staticmethod
    def _governance_checks(psi: float) -> list[ModelGovernanceCheck]:
        return [
            ModelGovernanceCheck(
                key="sample",
                label="样本",
                status="checked_demo",
                evidence="固定种子、数据库 SHA-256 与时间切分已记录。",
            ),
            ModelGovernanceCheck(
                key="target",
                label="目标",
                status="needs_human_review",
                evidence="仅确认合成两年严重逾期标签；真实观察时点与表现窗口未验证。",
            ),
            ModelGovernanceCheck(
                key="leakage",
                label="泄漏",
                status="checked_demo",
                evidence="ID、日期、PII 与目标列均被服务端特征白名单排除。",
            ),
            ModelGovernanceCheck(
                key="oot",
                label="OOT",
                status="checked_demo",
                evidence="按申请日期冻结 Train、Validation 与 2025-11/12 OOT。",
            ),
            ModelGovernanceCheck(
                key="stability",
                label="稳定性",
                status="needs_human_review" if psi >= 0.1 else "checked_demo",
                evidence=f"Train→OOT 预测分布 PSI={psi:.4f}。",
            ),
            ModelGovernanceCheck(
                key="calibration",
                label="校准",
                status="needs_human_review",
                evidence="已计算 Brier/LogLoss，但未做真实样本校准或置信评估。",
            ),
            ModelGovernanceCheck(
                key="delivery",
                label="交付",
                status="needs_human_review",
                evidence="只生成带哈希 JSON 草稿；禁止生产上线和二进制模型加载。",
            ),
        ]
