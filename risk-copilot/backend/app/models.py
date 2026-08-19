"""Strict public and internal contracts for the local Risk Copilot workbench."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DateWindow(StrictModel):
    start: date
    end: date

    @model_validator(mode="after")
    def validate_window(self) -> DateWindow:
        if self.end < self.start:
            raise ValueError("end date must not be earlier than start date")
        if self.end == date.max:
            raise ValueError("end date is outside the supported range")
        if (self.end - self.start).days > 366:
            raise ValueError("date window cannot exceed 366 days")
        return self


class FilterClause(StrictModel):
    field: str = Field(min_length=1, max_length=64)
    operator: Literal["eq"] = "eq"
    value: str = Field(min_length=1, max_length=80)


class QueryPlan(StrictModel):
    version: Literal["1"] = "1"
    dataset_id: Literal["synthetic_credit_v1"] = "synthetic_credit_v1"
    dimensions: list[str] = Field(min_length=1, max_length=2)
    metrics: list[str] = Field(min_length=1, max_length=3)
    date_window: DateWindow
    filters: list[FilterClause] = Field(default_factory=list, max_length=3)
    order_by: str = Field(default="application_count", min_length=1, max_length=64)
    order_direction: Literal["asc", "desc"] = "desc"

    @field_validator("dimensions", "metrics")
    @classmethod
    def reject_duplicates(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("duplicate entries are not allowed")
        return value


class DraftRequest(StrictModel):
    prompt: str = Field(min_length=3, max_length=500)


class Preview(StrictModel):
    preview_id: str
    approval_token: str
    expires_at: str
    plan: QueryPlan
    sql: str
    parameters: list[Any]
    max_rows: int
    masking: Literal["always_on"] = "always_on"
    data_notice: Literal["synthetic_demo_only"] = "synthetic_demo_only"


class DraftResponse(StrictModel):
    status: Literal["preview_ready", "clarification_required", "unsupported", "blocked"]
    mode: Literal["deterministic_demo"] = "deterministic_demo"
    message: str
    questions: list[str] = Field(default_factory=list)
    supported_examples: list[str] = Field(default_factory=list)
    preview: Preview | None = None


class ExecutionRequest(StrictModel):
    preview_id: str = Field(min_length=16, max_length=80)
    approval_token: str = Field(min_length=32, max_length=256)
    confirmed: Literal[True]


class QueryResult(StrictModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    duration_ms: int
    query_hash: str
    data_notice: Literal["synthetic_demo_only"] = "synthetic_demo_only"


class HealthResponse(StrictModel):
    status: Literal["ok", "degraded"]
    version: str
    access_mode: Literal["bearer_token", "loopback_only"]
    data_mode: Literal["synthetic_demo_only"]
    llm_mode: Literal["disabled"]
    database_mode: Literal["sqlite_read_only"]
    audit_integrity: Literal["hmac_chain"]


class AuditVerification(StrictModel):
    valid: bool
    events_checked: int
    first_invalid_sequence: int | None = None


class CapabilityState(StrictModel):
    status: Literal["implemented_demo", "disabled", "not_supported"]
    interactive: bool = False
    detail: str


class CapabilitiesResponse(StrictModel):
    data_agent: CapabilityState
    analytics_agent: CapabilityState
    model_agent: CapabilityState
    data_center: CapabilityState
    governance_center: CapabilityState
    external_llm: CapabilityState
    production_database: CapabilityState
    truth_boundary: str


class DistributionItem(StrictModel):
    key: str
    label: str
    count: int
    share: float


class SchemaField(StrictModel):
    key: str
    label: str
    data_type: str
    classification: Literal["L0_synthetic", "L3_identifier"]
    usage: str
    masked_in_preview: bool = False


class DatasetProfile(StrictModel):
    row_count: int
    date_start: date
    date_end: date
    positive_count: int
    positive_rate: float
    average_monthly_income: float
    missing_cells: int


class DatasetOverview(StrictModel):
    dataset_id: Literal["synthetic_credit_v1"] = "synthetic_credit_v1"
    name: str
    classification: Literal["synthetic_demo_only"] = "synthetic_demo_only"
    generator_version: str
    seed: int
    data_hash: str
    profile: DatasetProfile
    distributions: dict[str, list[DistributionItem]]
    schema_fields: list[SchemaField]
    preview_columns: list[str]
    preview_rows: list[dict[str, Any]]
    notices: list[str]


class PublicSettings(StrictModel):
    deployment_mode: Literal["single_user_local"] = "single_user_local"
    api_access_mode: Literal["bearer_token", "loopback_only"]
    database_connection: str
    database_readonly: Literal[True] = True
    external_llm_enabled: Literal[False] = False
    secrets_persisted: Literal[False] = False
    masking_mode: Literal["always_on"] = "always_on"
    audit_mode: Literal["hmac_chain"] = "hmac_chain"
    max_rows: int
    query_timeout_ms: int
    max_response_bytes: int
    production_connections_supported: Literal[False] = False
    editable_fields: list[str] = Field(default_factory=list)
    notices: list[str]


class AuditEventView(StrictModel):
    sequence: int
    occurred_at: str
    action: str
    status: str
    object_id: str | None = None
    plan_hash_prefix: str | None = None
    rows_returned: int | None = None
    duration_ms: int | None = None
    reason_code: str | None = None


class AuditEventPage(StrictModel):
    integrity: AuditVerification
    events: list[AuditEventView]
    total_returned: int
    data_notice: Literal["no_result_rows_or_secrets"] = "no_result_rows_or_secrets"


class AnalyticsTemplate(StrictModel):
    template_id: Literal["asset_quality", "ab_experiment"]
    title: str
    description: str
    methodology_version: str
    supported_dimensions: list[str]
    limitations: list[str]


class AnalyticsTemplatesResponse(StrictModel):
    templates: list[AnalyticsTemplate]
    data_notice: Literal["synthetic_demo_only"] = "synthetic_demo_only"


class AnalyticsRunRequest(StrictModel):
    template_id: Literal["asset_quality", "ab_experiment"]
    date_window: DateWindow
    dimension: Literal["channel", "product_type", "interest_rate_tier", "age_group"] = (
        "interest_rate_tier"
    )


class RateEstimate(StrictModel):
    sample_size: int
    positive_count: int
    rate: float
    ci_low: float
    ci_high: float


class AssetQualityPoint(StrictModel):
    period: str
    segment: str
    estimate: RateEstimate
    anomaly: bool


class AssetQualitySegment(StrictModel):
    segment: str
    estimate: RateEstimate


class AssetQualityResult(StrictModel):
    overall: RateEstimate
    timeline: list[AssetQualityPoint]
    segments: list[AssetQualitySegment]
    anomaly_rule: str


class ExperimentGroup(StrictModel):
    group: Literal["control", "treatment"]
    label: str
    estimate: RateEstimate


class ExperimentResult(StrictModel):
    groups: list[ExperimentGroup]
    absolute_difference: float
    relative_difference: float | None
    difference_ci_low: float
    difference_ci_high: float
    z_statistic: float
    p_value: float
    significant_at_5pct: bool
    estimated_mde_80pct: float
    randomization_unit: str
    assignment_rule: str
    primary_metric: str


class AnalyticsRunResponse(StrictModel):
    run_id: str
    template_id: Literal["asset_quality", "ab_experiment"]
    title: str
    status: Literal["completed_demo"] = "completed_demo"
    methodology_version: str
    data_hash: str
    analysis_hash: str
    sample_size: int
    duration_ms: int
    findings: list[str]
    limitations: list[str]
    asset_quality: AssetQualityResult | None = None
    experiment: ExperimentResult | None = None
    data_notice: Literal["synthetic_demo_only"] = "synthetic_demo_only"
    human_review_required: Literal[True] = True


ModelGateKey = Literal[
    "sample",
    "target",
    "leakage",
    "oot",
    "stability",
    "calibration",
    "delivery",
]


class ModelSpecResponse(StrictModel):
    spec_id: Literal["synthetic_lr_scorecard_v1"] = "synthetic_lr_scorecard_v1"
    spec_hash: str
    dataset_id: Literal["synthetic_credit_v1"] = "synthetic_credit_v1"
    dataset_hash: str
    algorithm: Literal["logistic_regression_woe"] = "logistic_regression_woe"
    target: Literal["serious_dlqin_2yrs"] = "serious_dlqin_2yrs"
    observation_period: str
    train_window: str
    validation_window: str
    oot_window: str
    feature_set: list[str]
    excluded_fields: list[str]
    required_confirmations: list[ModelGateKey]
    notices: list[str]


class ModelRunRequest(StrictModel):
    spec_hash: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    confirmations: list[ModelGateKey] = Field(min_length=7, max_length=7)

    @field_validator("confirmations")
    @classmethod
    def reject_duplicate_confirmations(cls, value: list[ModelGateKey]) -> list[ModelGateKey]:
        if len(value) != len(set(value)):
            raise ValueError("duplicate confirmations are not allowed")
        return value


class ModelSplitMetrics(StrictModel):
    split: Literal["train", "validation", "oot"]
    sample_size: int
    positive_count: int
    positive_rate: float
    auc: float
    ks: float
    brier_score: float
    log_loss: float


class FeatureAssessment(StrictModel):
    feature: str
    label: str
    information_value: float
    coefficient: float
    direction: Literal["higher_woe_increases_risk", "higher_woe_reduces_risk", "neutral"]
    bin_count: int


class ThresholdScenario(StrictModel):
    scenario: Literal["conservative", "balanced", "growth"]
    label: str
    approve_max_probability: float
    review_max_probability: float
    approval_rate: float
    review_rate: float
    rejection_rate: float
    approved_positive_rate: float


class ModelGovernanceCheck(StrictModel):
    key: ModelGateKey
    label: str
    status: Literal["checked_demo", "needs_human_review"]
    evidence: str


class ConfusionMatrix(StrictModel):
    threshold: float
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int
    precision: float
    recall: float
    specificity: float


class ModelRunResponse(StrictModel):
    run_id: str
    status: Literal["draft_report"] = "draft_report"
    spec_hash: str
    dataset_hash: str
    model_version: str
    duration_ms: int
    splits: list[ModelSplitMetrics]
    features: list[FeatureAssessment]
    psi_train_to_oot: float
    confusion_matrix_oot: ConfusionMatrix
    threshold_scenarios: list[ThresholdScenario]
    scorecard: dict[str, Any]
    export_artifact: dict[str, Any]
    governance_checks: list[ModelGovernanceCheck]
    findings: list[str]
    limitations: list[str]
    human_approved: Literal[False] = False
    production_ready: Literal[False] = False
    data_notice: Literal["synthetic_demo_only"] = "synthetic_demo_only"
