"""FastAPI application factory for the local three-Agent Risk Copilot workbench."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from .analytics import ANALYTICS_TEMPLATES, AnalyticsError
from .approvals import ApprovalError
from .audit import AuditEventInput
from .catalog import CatalogError
from .config import Settings
from .modeling import ModelGovernanceError
from .models import (
    AnalyticsRunRequest,
    AnalyticsRunResponse,
    AnalyticsTemplatesResponse,
    AuditEventPage,
    AuditVerification,
    CapabilitiesResponse,
    CapabilityState,
    DatasetOverview,
    DraftRequest,
    DraftResponse,
    ExecutionRequest,
    HealthResponse,
    ModelRunRequest,
    ModelRunResponse,
    ModelSpecResponse,
    Preview,
    PublicSettings,
    QueryResult,
)
from .planner import SUPPORTED_EXAMPLES
from .query_compiler import QueryCompilationError
from .query_executor import QueryExecutionError
from .security import SecurityHeadersMiddleware, require_api_access
from .services import Services


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


AccessDependency = Annotated[None, Depends(require_api_access)]


def _safe_validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    return [
        {
            "location": [str(item) for item in error.get("loc", ())],
            "type": str(error.get("type", "validation_error")),
            "message": str(error.get("msg", "Invalid request")),
        }
        for error in exc.errors()
    ]


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings.from_env()
    services = Services.build(resolved_settings)
    app = FastAPI(
        title="Risk Copilot API",
        version="0.4.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.services = services

    def ensure_audit_integrity() -> None:
        if not services.audit.verify().valid:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "code": "audit_integrity_failed",
                    "message": "审计完整性异常，数据操作已停止。",
                },
            )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIdMiddleware)
    if resolved_settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved_settings.allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["X-Request-ID"],
            max_age=600,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Do not echo approval tokens or other submitted values in validation responses.
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "code": "request_validation_failed",
                "message": "请求格式不符合严格接口契约。",
                "errors": _safe_validation_errors(exc),
            },
        )

    @app.get("/api/v1/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        verification = services.audit.verify()
        return HealthResponse(
            status="ok" if verification.valid else "degraded",
            version="0.4.0",
            access_mode="bearer_token" if resolved_settings.api_token else "loopback_only",
            data_mode="synthetic_demo_only",
            llm_mode="disabled",
            database_mode="sqlite_read_only",
            audit_integrity="hmac_chain",
        )

    @app.get("/api/v1/capabilities", response_model=CapabilitiesResponse)
    def capabilities(_access: AccessDependency) -> CapabilitiesResponse:
        return CapabilitiesResponse(
            data_agent=CapabilityState(
                status="implemented_demo",
                interactive=True,
                detail="受控 QueryPlan、单次批准、只读执行、脱敏与结果图表。",
            ),
            analytics_agent=CapabilityState(
                status="implemented_demo",
                interactive=True,
                detail="资产质量与 A/B 方法两个确定性模板。",
            ),
            model_agent=CapabilityState(
                status="implemented_demo",
                interactive=True,
                detail="受控 WOE+LR、时间外验证、指标与 JSON 草稿导出。",
            ),
            data_center=CapabilityState(
                status="implemented_demo",
                interactive=True,
                detail="数据字典、分布、哈希、质量概览和脱敏预览。",
            ),
            governance_center=CapabilityState(
                status="implemented_demo",
                interactive=True,
                detail="运行配置、安全边界与 HMAC 审计事件。",
            ),
            external_llm=CapabilityState(
                status="disabled",
                detail="未配置、未调用、未保存 API Key。",
            ),
            production_database=CapabilityState(
                status="not_supported",
                detail="当前仅支持内置 SQLite 合成演示库。",
            ),
            truth_boundary="Synthetic local experiments are not production or business validation.",
        )

    @app.get("/api/v1/settings/public", response_model=PublicSettings)
    def public_settings(_access: AccessDependency) -> PublicSettings:
        return PublicSettings(
            api_access_mode="bearer_token" if resolved_settings.api_token else "loopback_only",
            database_connection="synthetic_credit_v1 · SQLite",
            max_rows=resolved_settings.max_rows,
            query_timeout_ms=resolved_settings.query_timeout_ms,
            max_response_bytes=resolved_settings.max_response_bytes,
            notices=[
                "此页面只展示服务端强制策略，不回显或保存数据库密码与 LLM Key。",
                "生产连接、多 Provider 与可编辑安全策略仍未开放。",
            ],
        )

    @app.get("/api/v1/catalog")
    def catalog(_access: AccessDependency) -> dict[str, Any]:
        return {
            "dataset_id": services.catalog.dataset_id,
            "classification": "synthetic_demo_only",
            "dimensions": [
                {"key": item.key, "label": item.label}
                for item in services.catalog.dimensions.values()
            ],
            "metrics": [
                {"key": item.key, "label": item.label} for item in services.catalog.metrics.values()
            ],
            "examples": list(SUPPORTED_EXAMPLES),
        }

    @app.get("/api/v1/datasets/overview", response_model=DatasetOverview)
    def dataset_overview(_access: AccessDependency) -> DatasetOverview:
        ensure_audit_integrity()
        return services.datasets.overview()

    @app.get("/api/v1/analytics-agent/templates", response_model=AnalyticsTemplatesResponse)
    def analytics_templates(_access: AccessDependency) -> AnalyticsTemplatesResponse:
        return AnalyticsTemplatesResponse(templates=list(ANALYTICS_TEMPLATES))

    @app.post("/api/v1/analytics-agent/runs", response_model=AnalyticsRunResponse)
    def run_analytics(
        body: AnalyticsRunRequest, request: Request, _access: AccessDependency
    ) -> AnalyticsRunResponse:
        ensure_audit_integrity()
        request_id = request.state.request_id
        try:
            result = services.analytics.run(body)
        except AnalyticsError as exc:
            services.audit.append(
                AuditEventInput(
                    action="analytics_agent.run",
                    status="blocked",
                    request_id=request_id,
                    reason_code=exc.reason_code,
                )
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": exc.reason_code, "message": exc.safe_message},
            ) from exc
        services.audit.append(
            AuditEventInput(
                action="analytics_agent.run",
                status="success",
                request_id=request_id,
                object_id=result.run_id,
                plan_hash=result.analysis_hash,
                rows_returned=result.sample_size,
                duration_ms=result.duration_ms,
            )
        )
        return result

    @app.get("/api/v1/model-agent/spec", response_model=ModelSpecResponse)
    def model_spec(_access: AccessDependency) -> ModelSpecResponse:
        ensure_audit_integrity()
        return services.modeling.spec()

    @app.post("/api/v1/model-agent/runs", response_model=ModelRunResponse)
    def run_model(
        body: ModelRunRequest, request: Request, _access: AccessDependency
    ) -> ModelRunResponse:
        ensure_audit_integrity()
        request_id = request.state.request_id
        try:
            result = services.modeling.run(body)
        except ModelGovernanceError as exc:
            services.audit.append(
                AuditEventInput(
                    action="model_agent.run",
                    status="blocked",
                    request_id=request_id,
                    reason_code=exc.reason_code,
                )
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": exc.reason_code, "message": exc.safe_message},
            ) from exc
        services.audit.append(
            AuditEventInput(
                action="model_agent.run",
                status="success",
                request_id=request_id,
                object_id=result.run_id,
                plan_hash=result.spec_hash,
                rows_returned=sum(item.sample_size for item in result.splits),
                duration_ms=result.duration_ms,
            )
        )
        return result

    @app.post("/api/v1/data-agent/drafts", response_model=DraftResponse)
    def create_draft(
        body: DraftRequest, request: Request, _access: AccessDependency
    ) -> DraftResponse:
        ensure_audit_integrity()
        decision = services.planner.plan(body.prompt)
        request_id = request.state.request_id
        if decision.plan is None:
            services.audit.append(
                AuditEventInput(
                    action="data_agent.draft",
                    status="blocked" if decision.status == "blocked" else decision.status,
                    request_id=request_id,
                    reason_code=decision.status,
                )
            )
            return DraftResponse(
                status=decision.status,
                message=decision.message,
                questions=list(decision.questions),
                supported_examples=list(SUPPORTED_EXAMPLES),
            )

        try:
            compiled = services.compiler.compile(decision.plan)
        except (CatalogError, QueryCompilationError) as exc:
            services.audit.append(
                AuditEventInput(
                    action="data_agent.draft",
                    status="blocked",
                    request_id=request_id,
                    reason_code="plan_policy_rejected",
                )
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "plan_policy_rejected", "message": str(exc)},
            ) from exc
        approval = services.approvals.create(compiled)
        services.audit.append(
            AuditEventInput(
                action="data_agent.preview",
                status="success",
                request_id=request_id,
                object_id=approval.preview_id,
                plan_hash=compiled.query_hash,
            )
        )
        return DraftResponse(
            status="preview_ready",
            message=decision.message,
            supported_examples=list(SUPPORTED_EXAMPLES),
            preview=Preview(
                preview_id=approval.preview_id,
                approval_token=approval.approval_token,
                expires_at=approval.expires_at,
                plan=decision.plan,
                sql=compiled.sql,
                parameters=list(compiled.parameters),
                max_rows=resolved_settings.max_rows,
            ),
        )

    @app.post("/api/v1/data-agent/executions", response_model=QueryResult)
    def execute_query(
        body: ExecutionRequest, request: Request, _access: AccessDependency
    ) -> QueryResult:
        ensure_audit_integrity()
        request_id = request.state.request_id
        try:
            stored = services.approvals.consume(body.preview_id, body.approval_token)
        except ApprovalError as exc:
            services.audit.append(
                AuditEventInput(
                    action="data_agent.execute",
                    status="blocked",
                    request_id=request_id,
                    object_id=body.preview_id,
                    reason_code=exc.reason_code,
                )
            )
            error_status = (
                status.HTTP_403_FORBIDDEN
                if exc.reason_code == "approval_invalid"
                else status.HTTP_409_CONFLICT
            )
            raise HTTPException(
                status_code=error_status,
                detail={"code": exc.reason_code, "message": exc.safe_message},
            ) from exc

        try:
            compiled = services.compiler.compile(stored.plan())
        except (ValueError, CatalogError, QueryCompilationError) as exc:
            services.audit.append(
                AuditEventInput(
                    action="data_agent.execute",
                    status="blocked",
                    request_id=request_id,
                    object_id=body.preview_id,
                    reason_code="stored_plan_invalid",
                )
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "stored_plan_invalid", "message": "已批准计划无法重新验证。"},
            ) from exc
        if compiled.query_hash != stored.query_hash:
            services.audit.append(
                AuditEventInput(
                    action="data_agent.execute",
                    status="blocked",
                    request_id=request_id,
                    object_id=body.preview_id,
                    plan_hash=compiled.query_hash,
                    reason_code="stored_plan_tampered",
                )
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "stored_plan_tampered", "message": "查询计划完整性校验失败。"},
            )

        try:
            outcome = services.executor.execute(compiled)
        except QueryExecutionError as exc:
            services.audit.append(
                AuditEventInput(
                    action="data_agent.execute",
                    status="error",
                    request_id=request_id,
                    object_id=body.preview_id,
                    plan_hash=compiled.query_hash,
                    reason_code=exc.reason_code,
                )
            )
            error_status = (
                status.HTTP_408_REQUEST_TIMEOUT
                if exc.reason_code == "query_timeout"
                else status.HTTP_400_BAD_REQUEST
            )
            raise HTTPException(
                status_code=error_status,
                detail={"code": exc.reason_code, "message": exc.safe_message},
            ) from exc

        services.audit.append(
            AuditEventInput(
                action="data_agent.execute",
                status="success",
                request_id=request_id,
                object_id=body.preview_id,
                plan_hash=compiled.query_hash,
                rows_returned=len(outcome.rows),
                duration_ms=outcome.duration_ms,
            )
        )
        return QueryResult(
            columns=list(outcome.columns),
            rows=list(outcome.rows),
            row_count=len(outcome.rows),
            truncated=outcome.truncated,
            duration_ms=outcome.duration_ms,
            query_hash=compiled.query_hash,
        )

    @app.get("/api/v1/audit/verify", response_model=AuditVerification)
    def verify_audit(_access: AccessDependency) -> AuditVerification:
        result = services.audit.verify()
        return AuditVerification(
            valid=result.valid,
            events_checked=result.events_checked,
            first_invalid_sequence=result.first_invalid_sequence,
        )

    @app.get("/api/v1/audit/events", response_model=AuditEventPage)
    def audit_events(
        _access: AccessDependency,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> AuditEventPage:
        verification = services.audit.verify()
        events = services.audit.recent_events(limit)
        return AuditEventPage(
            integrity=AuditVerification(
                valid=verification.valid,
                events_checked=verification.events_checked,
                first_invalid_sequence=verification.first_invalid_sequence,
            ),
            events=events,
            total_returned=len(events),
        )

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

    return app
