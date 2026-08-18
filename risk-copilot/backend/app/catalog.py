"""Server-owned dataset policy and schema validation."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


class CatalogError(ValueError):
    """Raised when a plan refers to data outside the server-owned catalog."""


@dataclass(frozen=True, slots=True)
class Dimension:
    key: str
    column: str
    label: str


@dataclass(frozen=True, slots=True)
class Metric:
    key: str
    expression: str
    label: str
    required_columns: frozenset[str]


@dataclass(frozen=True, slots=True)
class DatasetCatalog:
    dataset_id: str
    table: str
    date_column: str
    dimensions: dict[str, Dimension]
    metrics: dict[str, Metric]
    filter_columns: dict[str, str]
    filter_values: dict[str, frozenset[str]]
    allowed_functions: frozenset[str]

    @property
    def readable_columns(self) -> frozenset[str]:
        columns = {self.date_column, *self.filter_columns.values()}
        columns.update(dimension.column for dimension in self.dimensions.values())
        for metric in self.metrics.values():
            columns.update(metric.required_columns)
        return frozenset(columns)

    def dimension(self, key: str) -> Dimension:
        try:
            return self.dimensions[key]
        except KeyError as exc:
            raise CatalogError(f"dimension is not allowed: {key}") from exc

    def metric(self, key: str) -> Metric:
        try:
            return self.metrics[key]
        except KeyError as exc:
            raise CatalogError(f"metric is not allowed: {key}") from exc

    def filter_column(self, key: str, value: str) -> str:
        try:
            column = self.filter_columns[key]
            allowed = self.filter_values[key]
        except KeyError as exc:
            raise CatalogError(f"filter is not allowed: {key}") from exc
        if value not in allowed:
            raise CatalogError(f"filter value is not allowed for {key}")
        return column

    def validate_database(self, path: Path) -> None:
        resolved = path.resolve(strict=True)
        uri = f"{resolved.as_uri()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
        try:
            rows = connection.execute(f'PRAGMA table_info("{self.table}")').fetchall()
        finally:
            connection.close()
        available = {str(row[1]) for row in rows}
        missing = self.readable_columns - available
        if missing:
            raise CatalogError(f"demo database is missing required columns: {sorted(missing)}")


SYNTHETIC_CREDIT_CATALOG = DatasetCatalog(
    dataset_id="synthetic_credit_v1",
    table="loan_applications",
    date_column="application_date",
    dimensions={
        "channel": Dimension("channel", "channel", "渠道"),
        "product_type": Dimension("product_type", "product_type", "产品类型"),
        "interest_rate_tier": Dimension("interest_rate_tier", "interest_rate_tier", "利率分层"),
        "age_group": Dimension("age_group", "age_group", "年龄分组"),
    },
    metrics={
        "application_count": Metric("application_count", "COUNT(*)", "申请量", frozenset()),
        "serious_delinquency_rate": Metric(
            "serious_delinquency_rate",
            'ROUND(AVG(CASE WHEN "serious_dlqin_2yrs" = 1 THEN 1.0 ELSE 0.0 END), 6)',
            "两年严重逾期率",
            frozenset({"serious_dlqin_2yrs"}),
        ),
        "average_monthly_income": Metric(
            "average_monthly_income",
            'ROUND(AVG("monthly_income"), 2)',
            "平均月收入",
            frozenset({"monthly_income"}),
        ),
    },
    filter_columns={
        "channel": "channel",
        "product_type": "product_type",
        "interest_rate_tier": "interest_rate_tier",
    },
    filter_values={
        "channel": frozenset({"APP", "Web", "小程序", "线下"}),
        "product_type": frozenset({"现金贷", "消费分期", "信用卡"}),
        "interest_rate_tier": frozenset({"12%", "18%", "24%"}),
    },
    allowed_functions=frozenset({"count", "avg", "round"}),
)
