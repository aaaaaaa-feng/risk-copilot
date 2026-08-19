export type ViewKey = "data" | "analytics" | "model" | "datasets" | "governance";

export type Health = {
  status: "ok" | "degraded";
  version: string;
  access_mode: "bearer_token" | "loopback_only";
  data_mode: "synthetic_demo_only";
  llm_mode: "disabled";
  database_mode: "sqlite_read_only";
  audit_integrity: "hmac_chain";
};

export type CapabilityState = {
  status: "implemented_demo" | "disabled" | "not_supported";
  interactive: boolean;
  detail: string;
};

export type Capabilities = {
  data_agent: CapabilityState;
  analytics_agent: CapabilityState;
  model_agent: CapabilityState;
  data_center: CapabilityState;
  governance_center: CapabilityState;
  external_llm: CapabilityState;
  production_database: CapabilityState;
  truth_boundary: string;
};

export type DateWindow = {
  start: string;
  end: string;
};

export type FilterClause = {
  field: string;
  operator: "eq";
  value: string;
};

export type QueryPlan = {
  version: "1";
  dataset_id: "synthetic_credit_v1";
  dimensions: string[];
  metrics: string[];
  date_window: DateWindow;
  filters: FilterClause[];
  order_by: string;
  order_direction: "asc" | "desc";
};

export type PreviewPayload = {
  preview_id: string;
  approval_token: string;
  expires_at: string;
  plan: QueryPlan;
  sql: string;
  parameters: unknown[];
  max_rows: number;
  masking: "always_on";
  data_notice: "synthetic_demo_only";
};

export type PreviewView = Omit<PreviewPayload, "approval_token">;

export type DraftResponse = {
  status: "preview_ready" | "clarification_required" | "unsupported" | "blocked";
  mode: "deterministic_demo";
  message: string;
  questions: string[];
  supported_examples: string[];
  preview: PreviewPayload | null;
};

export type QueryResult = {
  columns: string[];
  rows: Array<Record<string, unknown>>;
  row_count: number;
  truncated: boolean;
  duration_ms: number;
  query_hash: string;
  data_notice: "synthetic_demo_only";
};

export type AuditVerification = {
  valid: boolean;
  events_checked: number;
  first_invalid_sequence: number | null;
};

export type AuditEvent = {
  sequence: number;
  occurred_at: string;
  action: string;
  status: string;
  object_id: string | null;
  plan_hash_prefix: string | null;
  rows_returned: number | null;
  duration_ms: number | null;
  reason_code: string | null;
};

export type AuditEventPage = {
  integrity: AuditVerification;
  events: AuditEvent[];
  total_returned: number;
  data_notice: "no_result_rows_or_secrets";
};

export type DistributionItem = {
  key: string;
  label: string;
  count: number;
  share: number;
};

export type SchemaField = {
  key: string;
  label: string;
  data_type: string;
  classification: "L0_synthetic" | "L3_identifier";
  usage: string;
  masked_in_preview: boolean;
};

export type DatasetOverview = {
  dataset_id: "synthetic_credit_v1";
  name: string;
  classification: "synthetic_demo_only";
  generator_version: string;
  seed: number;
  data_hash: string;
  profile: {
    row_count: number;
    date_start: string;
    date_end: string;
    positive_count: number;
    positive_rate: number;
    average_monthly_income: number;
    missing_cells: number;
  };
  distributions: Record<string, DistributionItem[]>;
  schema_fields: SchemaField[];
  preview_columns: string[];
  preview_rows: Array<Record<string, unknown>>;
  notices: string[];
};

export type PublicSettings = {
  deployment_mode: "single_user_local";
  api_access_mode: "bearer_token" | "loopback_only";
  database_connection: string;
  database_readonly: true;
  external_llm_enabled: false;
  secrets_persisted: false;
  masking_mode: "always_on";
  audit_mode: "hmac_chain";
  max_rows: number;
  query_timeout_ms: number;
  max_response_bytes: number;
  production_connections_supported: false;
  editable_fields: string[];
  notices: string[];
};

export type AnalyticsTemplateId = "asset_quality" | "ab_experiment";

export type AnalyticsTemplate = {
  template_id: AnalyticsTemplateId;
  title: string;
  description: string;
  methodology_version: string;
  supported_dimensions: string[];
  limitations: string[];
};

export type RateEstimate = {
  sample_size: number;
  positive_count: number;
  rate: number;
  ci_low: number;
  ci_high: number;
};

export type AnalyticsResult = {
  run_id: string;
  template_id: AnalyticsTemplateId;
  title: string;
  status: "completed_demo";
  methodology_version: string;
  data_hash: string;
  analysis_hash: string;
  sample_size: number;
  duration_ms: number;
  findings: string[];
  limitations: string[];
  asset_quality: {
    overall: RateEstimate;
    timeline: Array<{
      period: string;
      segment: string;
      estimate: RateEstimate;
      anomaly: boolean;
    }>;
    segments: Array<{ segment: string; estimate: RateEstimate }>;
    anomaly_rule: string;
  } | null;
  experiment: {
    groups: Array<{ group: "control" | "treatment"; label: string; estimate: RateEstimate }>;
    absolute_difference: number;
    relative_difference: number | null;
    difference_ci_low: number;
    difference_ci_high: number;
    z_statistic: number;
    p_value: number;
    significant_at_5pct: boolean;
    estimated_mde_80pct: number;
    randomization_unit: string;
    assignment_rule: string;
    primary_metric: string;
  } | null;
  data_notice: "synthetic_demo_only";
  human_review_required: true;
};

export type ModelGateKey =
  | "sample"
  | "target"
  | "leakage"
  | "oot"
  | "stability"
  | "calibration"
  | "delivery";

export type ModelSpec = {
  spec_id: "synthetic_lr_scorecard_v1";
  spec_hash: string;
  dataset_id: "synthetic_credit_v1";
  dataset_hash: string;
  algorithm: "logistic_regression_woe";
  target: "serious_dlqin_2yrs";
  observation_period: string;
  train_window: string;
  validation_window: string;
  oot_window: string;
  feature_set: string[];
  excluded_fields: string[];
  required_confirmations: ModelGateKey[];
  notices: string[];
};

export type ModelReport = {
  run_id: string;
  status: "draft_report";
  spec_hash: string;
  dataset_hash: string;
  model_version: string;
  duration_ms: number;
  splits: Array<{
    split: "train" | "validation" | "oot";
    sample_size: number;
    positive_count: number;
    positive_rate: number;
    auc: number;
    ks: number;
    brier_score: number;
    log_loss: number;
  }>;
  features: Array<{
    feature: string;
    label: string;
    information_value: number;
    coefficient: number;
    direction: string;
    bin_count: number;
  }>;
  psi_train_to_oot: number;
  confusion_matrix_oot: {
    threshold: number;
    true_positive: number;
    false_positive: number;
    true_negative: number;
    false_negative: number;
    precision: number;
    recall: number;
    specificity: number;
  };
  threshold_scenarios: Array<{
    scenario: "conservative" | "balanced" | "growth";
    label: string;
    approve_max_probability: number;
    review_max_probability: number;
    approval_rate: number;
    review_rate: number;
    rejection_rate: number;
    approved_positive_rate: number;
  }>;
  scorecard: Record<string, unknown>;
  export_artifact: Record<string, unknown> & { artifact_hash: string; run_id: string };
  governance_checks: Array<{
    key: ModelGateKey;
    label: string;
    status: "checked_demo" | "needs_human_review";
    evidence: string;
  }>;
  findings: string[];
  limitations: string[];
  human_approved: false;
  production_ready: false;
  data_notice: "synthetic_demo_only";
};
