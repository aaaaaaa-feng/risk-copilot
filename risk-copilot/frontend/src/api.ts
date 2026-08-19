import type {
  AnalyticsResult,
  AnalyticsTemplateId,
  AnalyticsTemplate,
  AuditEventPage,
  AuditVerification,
  Capabilities,
  DatasetOverview,
  DateWindow,
  DraftResponse,
  Health,
  ModelGateKey,
  ModelReport,
  ModelSpec,
  PublicSettings,
  QueryResult,
} from "./types";

const API_ROOT = "/api/v1";

type ApiProblem = {
  detail?: { code?: string; message?: string } | string;
  code?: string;
  message?: string;
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function headers(apiToken: string, hasBody = false): HeadersInit {
  const result: Record<string, string> = {};
  if (hasBody) result["Content-Type"] = "application/json";
  if (apiToken.trim()) result.Authorization = `Bearer ${apiToken.trim()}`;
  return result;
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_ROOT}${path}`, {
    ...init,
    cache: "no-store",
  });
  const payload = (await response.json().catch(() => ({}))) as ApiProblem & T;
  if (!response.ok) {
    const detail = payload.detail;
    const code =
      (typeof detail === "object" ? detail.code : undefined) ??
      payload.code ??
      `http_${response.status}`;
    const message =
      (typeof detail === "object" ? detail.message : detail) ??
      payload.message ??
      "请求失败，请检查本地服务状态。";
    throw new ApiError(response.status, code, message);
  }
  return payload;
}

export function fetchHealth(): Promise<Health> {
  return requestJson<Health>("/health");
}

export function fetchCapabilities(apiToken: string): Promise<Capabilities> {
  return requestJson<Capabilities>("/capabilities", { headers: headers(apiToken) });
}

export function fetchPublicSettings(apiToken: string): Promise<PublicSettings> {
  return requestJson<PublicSettings>("/settings/public", { headers: headers(apiToken) });
}

export function fetchDatasetOverview(apiToken: string): Promise<DatasetOverview> {
  return requestJson<DatasetOverview>("/datasets/overview", { headers: headers(apiToken) });
}

export function createDraft(prompt: string, apiToken: string): Promise<DraftResponse> {
  return requestJson<DraftResponse>("/data-agent/drafts", {
    method: "POST",
    headers: headers(apiToken, true),
    body: JSON.stringify({ prompt }),
  });
}

export function executePreview(
  previewId: string,
  approvalToken: string,
  apiToken: string,
): Promise<QueryResult> {
  return requestJson<QueryResult>("/data-agent/executions", {
    method: "POST",
    headers: headers(apiToken, true),
    body: JSON.stringify({
      preview_id: previewId,
      approval_token: approvalToken,
      confirmed: true,
    }),
  });
}

export function verifyAudit(apiToken: string): Promise<AuditVerification> {
  return requestJson<AuditVerification>("/audit/verify", {
    headers: headers(apiToken),
  });
}

export function fetchAuditEvents(apiToken: string, limit = 50): Promise<AuditEventPage> {
  return requestJson<AuditEventPage>(`/audit/events?limit=${limit}`, {
    headers: headers(apiToken),
  });
}

export function fetchAnalyticsTemplates(apiToken: string): Promise<AnalyticsTemplate[]> {
  return requestJson<{ templates: AnalyticsTemplate[] }>("/analytics-agent/templates", {
    headers: headers(apiToken),
  }).then((payload) => payload.templates);
}

export function runAnalytics(
  templateId: AnalyticsTemplateId,
  dateWindow: DateWindow,
  dimension: string,
  apiToken: string,
): Promise<AnalyticsResult> {
  return requestJson<AnalyticsResult>("/analytics-agent/runs", {
    method: "POST",
    headers: headers(apiToken, true),
    body: JSON.stringify({
      template_id: templateId,
      date_window: dateWindow,
      dimension,
    }),
  });
}

export function fetchModelSpec(apiToken: string): Promise<ModelSpec> {
  return requestJson<ModelSpec>("/model-agent/spec", { headers: headers(apiToken) });
}

export function runModel(
  specHash: string,
  confirmations: ModelGateKey[],
  apiToken: string,
): Promise<ModelReport> {
  return requestJson<ModelReport>("/model-agent/runs", {
    method: "POST",
    headers: headers(apiToken, true),
    body: JSON.stringify({ spec_hash: specHash, confirmations }),
  });
}
