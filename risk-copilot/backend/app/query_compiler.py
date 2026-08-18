"""Compile server-validated QueryPlans into parameterized SQLite statements."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from .catalog import DatasetCatalog
from .models import QueryPlan

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class QueryCompilationError(ValueError):
    """Raised when a QueryPlan violates the dataset policy."""


@dataclass(frozen=True, slots=True)
class CompiledQuery:
    plan: QueryPlan
    sql: str
    parameters: tuple[Any, ...]
    output_columns: tuple[str, ...]
    query_hash: str


def _quote_identifier(value: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise QueryCompilationError("catalog contains an invalid SQL identifier")
    return f'"{value}"'


class QueryCompiler:
    def __init__(self, catalog: DatasetCatalog, max_rows: int) -> None:
        self.catalog = catalog
        self.max_rows = max_rows

    def compile(self, plan: QueryPlan) -> CompiledQuery:
        if plan.dataset_id != self.catalog.dataset_id:
            raise QueryCompilationError("dataset is not allowed")

        dimensions = [self.catalog.dimension(key) for key in plan.dimensions]
        metrics = [self.catalog.metric(key) for key in plan.metrics]
        available_order_keys = {*plan.dimensions, *plan.metrics}
        if plan.order_by not in available_order_keys:
            raise QueryCompilationError("order_by must reference a selected dimension or metric")

        select_items = [
            f"{_quote_identifier(item.column)} AS {_quote_identifier(item.key)}"
            for item in dimensions
        ]
        select_items.extend(
            f"{metric.expression} AS {_quote_identifier(metric.key)}" for metric in metrics
        )

        end_exclusive = plan.date_window.end + timedelta(days=1)
        where_items = [
            f"{_quote_identifier(self.catalog.date_column)} >= ?",
            f"{_quote_identifier(self.catalog.date_column)} < ?",
        ]
        parameters: list[Any] = [
            plan.date_window.start.isoformat(),
            end_exclusive.isoformat(),
        ]
        for clause in plan.filters:
            if clause.operator != "eq":
                raise QueryCompilationError("filter operator is not allowed")
            column = self.catalog.filter_column(clause.field, clause.value)
            where_items.append(f"{_quote_identifier(column)} = ?")
            parameters.append(clause.value)

        group_by = ", ".join(_quote_identifier(item.column) for item in dimensions)
        direction = "ASC" if plan.order_direction == "asc" else "DESC"
        sql = "\n".join(
            (
                "SELECT",
                "  " + ",\n  ".join(select_items),
                f"FROM {_quote_identifier(self.catalog.table)}",
                "WHERE " + "\n  AND ".join(where_items),
                f"GROUP BY {group_by}",
                f"ORDER BY {_quote_identifier(plan.order_by)} {direction}",
                "LIMIT ?",
            )
        )
        # Fetch one additional row so the executor can truthfully report truncation.
        parameters.append(self.max_rows + 1)

        canonical_plan = json.dumps(
            plan.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        digest_input = f"{canonical_plan}\n{sql}".encode()
        query_hash = hashlib.sha256(digest_input).hexdigest()
        return CompiledQuery(
            plan=plan,
            sql=sql,
            parameters=tuple(parameters),
            output_columns=tuple([*plan.dimensions, *plan.metrics]),
            query_hash=query_hash,
        )
