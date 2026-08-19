"""Application service composition."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .analytics import AnalyticsService
from .approvals import ApprovalStore
from .audit import AuditStore, load_or_create_hmac_key
from .catalog import SYNTHETIC_CREDIT_CATALOG, DatasetCatalog
from .config import Settings
from .datasets import DatasetService
from .demo_data import ensure_demo_database
from .modeling import ModelService
from .planner import DemoIntentPlanner
from .query_compiler import QueryCompiler
from .query_executor import ReadOnlySQLiteExecutor


@dataclass(frozen=True, slots=True)
class Services:
    settings: Settings
    catalog: DatasetCatalog
    planner: DemoIntentPlanner
    compiler: QueryCompiler
    executor: ReadOnlySQLiteExecutor
    audit: AuditStore
    approvals: ApprovalStore
    datasets: DatasetService
    analytics: AnalyticsService
    modeling: ModelService

    @classmethod
    def build(cls, settings: Settings) -> Services:
        runtime = settings.runtime_dir
        if runtime.is_symlink():
            raise RuntimeError("runtime directory must not be a symbolic link")
        runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(runtime, 0o700)

        demo_path = ensure_demo_database(settings.demo_db_path)
        catalog = SYNTHETIC_CREDIT_CATALOG
        catalog.validate_database(demo_path)

        audit_key = load_or_create_hmac_key(settings.audit_key_path)
        audit = AuditStore(settings.app_db_path, audit_key)
        approvals = ApprovalStore(settings.app_db_path, audit_key, settings.preview_ttl_seconds)
        compiler = QueryCompiler(catalog, settings.max_rows)
        executor = ReadOnlySQLiteExecutor(
            database_path=demo_path,
            catalog=catalog,
            timeout_ms=settings.query_timeout_ms,
            max_rows=settings.max_rows,
            max_response_bytes=settings.max_response_bytes,
        )
        datasets = DatasetService(demo_path)
        analytics = AnalyticsService(demo_path)
        modeling = ModelService(demo_path)
        return cls(
            settings=settings,
            catalog=catalog,
            planner=DemoIntentPlanner(),
            compiler=compiler,
            executor=executor,
            audit=audit,
            approvals=approvals,
            datasets=datasets,
            analytics=analytics,
            modeling=modeling,
        )
