from __future__ import annotations

import pytest

from backend.app.catalog import SYNTHETIC_CREDIT_CATALOG, CatalogError
from backend.app.models import DateWindow, FilterClause, QueryPlan
from backend.app.query_compiler import QueryCompilationError, QueryCompiler


def _plan(**changes: object) -> QueryPlan:
    values: dict[str, object] = {
        "dimensions": ["channel"],
        "metrics": ["application_count", "serious_delinquency_rate"],
        "date_window": DateWindow(start="2025-01-01", end="2025-03-31"),
        "filters": [],
    }
    values.update(changes)
    return QueryPlan.model_validate(values)


def test_compiler_uses_catalog_identifiers_and_bound_values() -> None:
    compiler = QueryCompiler(SYNTHETIC_CREDIT_CATALOG, max_rows=25)
    compiled = compiler.compile(
        _plan(filters=[FilterClause(field="interest_rate_tier", value="24%")])
    )

    assert 'FROM "loan_applications"' in compiled.sql
    assert '"interest_rate_tier" = ?' in compiled.sql
    assert "24%" not in compiled.sql
    assert compiled.parameters == ("2025-01-01", "2025-04-01", "24%", 26)
    assert len(compiled.query_hash) == 64


def test_unknown_dimension_is_rejected_by_catalog() -> None:
    compiler = QueryCompiler(SYNTHETIC_CREDIT_CATALOG, max_rows=25)
    with pytest.raises(CatalogError):
        compiler.compile(_plan(dimensions=["customer_name"]))


def test_unknown_filter_value_is_rejected() -> None:
    compiler = QueryCompiler(SYNTHETIC_CREDIT_CATALOG, max_rows=25)
    with pytest.raises(CatalogError):
        compiler.compile(_plan(filters=[FilterClause(field="interest_rate_tier", value="999%")]))


def test_order_key_must_be_selected() -> None:
    compiler = QueryCompiler(SYNTHETIC_CREDIT_CATALOG, max_rows=25)
    with pytest.raises(QueryCompilationError):
        compiler.compile(_plan(order_by="average_monthly_income"))
