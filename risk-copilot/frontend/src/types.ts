export type Health = {
  status: "ok" | "degraded";
  version: string;
  access_mode: "bearer_token" | "loopback_only";
  data_mode: "synthetic_demo_only";
  llm_mode: "disabled";
  database_mode: "sqlite_read_only";
  audit_integrity: "hmac_chain";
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
