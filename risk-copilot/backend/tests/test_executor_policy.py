from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.app.catalog import SYNTHETIC_CREDIT_CATALOG
from backend.app.demo_data import DemoDataIntegrityError, ensure_demo_database
from backend.app.models import DateWindow, QueryPlan
from backend.app.query_compiler import CompiledQuery
from backend.app.query_executor import QueryExecutionError, ReadOnlySQLiteExecutor


def test_authorizer_blocks_system_catalog_read(tmp_path: Path) -> None:
    database = ensure_demo_database(tmp_path / "demo.db")
    executor = ReadOnlySQLiteExecutor(
        database_path=database,
        catalog=SYNTHETIC_CREDIT_CATALOG,
        timeout_ms=1_000,
        max_rows=25,
        max_response_bytes=32_768,
    )
    harmless_plan = QueryPlan(
        dimensions=["channel"],
        metrics=["application_count"],
        date_window=DateWindow(start="2025-01-01", end="2025-03-31"),
    )
    malicious = CompiledQuery(
        plan=harmless_plan,
        sql="SELECT name FROM sqlite_master LIMIT 1",
        parameters=(),
        output_columns=("name",),
        query_hash="0" * 64,
    )

    with pytest.raises(QueryExecutionError) as blocked:
        executor.execute(malicious)
    assert blocked.value.reason_code == "query_rejected"


def test_authorizer_blocks_write_even_if_connection_policy_changes(tmp_path: Path) -> None:
    database = ensure_demo_database(tmp_path / "demo.db")
    executor = ReadOnlySQLiteExecutor(
        database_path=database,
        catalog=SYNTHETIC_CREDIT_CATALOG,
        timeout_ms=1_000,
        max_rows=25,
        max_response_bytes=32_768,
    )
    plan = QueryPlan(
        dimensions=["channel"],
        metrics=["application_count"],
        date_window=DateWindow(start="2025-01-01", end="2025-03-31"),
    )
    write = CompiledQuery(
        plan=plan,
        sql="DELETE FROM loan_applications",
        parameters=(),
        output_columns=(),
        query_hash="0" * 64,
    )
    with pytest.raises(QueryExecutionError):
        executor.execute(write)


def test_existing_demo_database_must_retain_synthetic_classification(tmp_path: Path) -> None:
    database = ensure_demo_database(tmp_path / "demo.db")
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "UPDATE demo_metadata SET value = 'REAL_DATA' WHERE key = 'classification'"
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(DemoDataIntegrityError, match="classification"):
        ensure_demo_database(database)


def test_progress_handler_terminates_resource_exhausting_query(tmp_path: Path) -> None:
    database = ensure_demo_database(tmp_path / "demo.db")
    executor = ReadOnlySQLiteExecutor(
        database_path=database,
        catalog=SYNTHETIC_CREDIT_CATALOG,
        timeout_ms=1,
        max_rows=25,
        max_response_bytes=32_768,
    )
    plan = QueryPlan(
        dimensions=["channel"],
        metrics=["application_count"],
        date_window=DateWindow(start="2025-01-01", end="2025-03-31"),
    )
    expensive = CompiledQuery(
        plan=plan,
        sql=(
            "SELECT COUNT(*) AS application_count "
            "FROM loan_applications AS a "
            "CROSS JOIN loan_applications AS b "
            "CROSS JOIN loan_applications AS c"
        ),
        parameters=(),
        output_columns=("application_count",),
        query_hash="0" * 64,
    )

    with pytest.raises(QueryExecutionError) as interrupted:
        executor.execute(expensive)
    assert interrupted.value.reason_code == "query_timeout"
