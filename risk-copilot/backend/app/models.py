"""Strict public and internal contracts for the Data Agent flow."""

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
