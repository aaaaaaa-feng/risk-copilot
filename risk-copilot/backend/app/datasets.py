"""Read-only synthetic dataset profiling and masked preview services."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from .demo_data import DEMO_GENERATOR_VERSION, DEMO_SEED
from .masking import mask_record
from .models import DatasetOverview, DatasetProfile, DistributionItem, SchemaField

_DIMENSION_LABELS = {
    "channel": "渠道",
    "product_type": "产品类型",
    "interest_rate_tier": "利率分层",
    "age_group": "年龄分组",
}

_DISTRIBUTION_QUERIES = {
    "channel": (
        'SELECT "channel" AS value, COUNT(*) AS count FROM loan_applications '
        'GROUP BY "channel" ORDER BY count DESC, value ASC'
    ),
    "product_type": (
        'SELECT "product_type" AS value, COUNT(*) AS count FROM loan_applications '
        'GROUP BY "product_type" ORDER BY count DESC, value ASC'
    ),
    "interest_rate_tier": (
        'SELECT "interest_rate_tier" AS value, COUNT(*) AS count FROM loan_applications '
        'GROUP BY "interest_rate_tier" ORDER BY count DESC, value ASC'
    ),
    "age_group": (
        'SELECT "age_group" AS value, COUNT(*) AS count FROM loan_applications '
        'GROUP BY "age_group" ORDER BY count DESC, value ASC'
    ),
}

_SCHEMA_FIELDS = (
    SchemaField(
        key="id",
        label="演示记录 ID",
        data_type="integer",
        classification="L0_synthetic",
        usage="仅用于本地记录定位，不进入模型",
    ),
    SchemaField(
        key="application_date",
        label="申请日期",
        data_type="date",
        classification="L0_synthetic",
        usage="时间窗口、时间外验证",
    ),
    SchemaField(
        key="channel",
        label="渠道",
        data_type="category",
        classification="L0_synthetic",
        usage="查询、分析、WOE 特征",
    ),
    SchemaField(
        key="product_type",
        label="产品类型",
        data_type="category",
        classification="L0_synthetic",
        usage="查询、分析、WOE 特征",
    ),
    SchemaField(
        key="interest_rate_tier",
        label="利率分层",
        data_type="category",
        classification="L0_synthetic",
        usage="查询、分析、WOE 特征",
    ),
    SchemaField(
        key="age",
        label="年龄",
        data_type="integer",
        classification="L0_synthetic",
        usage="建模前转换为固定年龄分箱",
    ),
    SchemaField(
        key="age_group",
        label="年龄分组",
        data_type="category",
        classification="L0_synthetic",
        usage="查询、分析、WOE 特征",
    ),
    SchemaField(
        key="monthly_income",
        label="月收入",
        data_type="decimal",
        classification="L0_synthetic",
        usage="聚合与固定收入分箱",
    ),
    SchemaField(
        key="serious_dlqin_2yrs",
        label="两年严重逾期标签",
        data_type="binary",
        classification="L0_synthetic",
        usage="演示查询指标与模型目标",
    ),
    SchemaField(
        key="customer_name",
        label="姓名",
        data_type="text",
        classification="L3_identifier",
        usage="仅用于验证脱敏，不进入分析或模型",
        masked_in_preview=True,
    ),
    SchemaField(
        key="phone",
        label="手机号",
        data_type="text",
        classification="L3_identifier",
        usage="仅用于验证脱敏，不进入分析或模型",
        masked_in_preview=True,
    ),
    SchemaField(
        key="email",
        label="邮箱",
        data_type="text",
        classification="L3_identifier",
        usage="仅用于验证脱敏，不进入分析或模型",
        masked_in_preview=True,
    ),
    SchemaField(
        key="is_synthetic",
        label="合成数据标识",
        data_type="binary",
        classification="L0_synthetic",
        usage="启动时完整性门禁",
    ),
)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65_536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def connect_readonly(path: Path) -> sqlite3.Connection:
    resolved = path.resolve(strict=True)
    connection = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True, timeout=1.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA trusted_schema=OFF")
    return connection


class DatasetService:
    """Expose only documented, masked facts about the immutable demo database."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path.resolve(strict=True)
        self.data_hash = file_sha256(self.database_path)

    def overview(self) -> DatasetOverview:
        connection = connect_readonly(self.database_path)
        try:
            profile_row = connection.execute(
                """
                SELECT
                    COUNT(*) AS row_count,
                    MIN(application_date) AS date_start,
                    MAX(application_date) AS date_end,
                    SUM(serious_dlqin_2yrs) AS positive_count,
                    AVG(serious_dlqin_2yrs) AS positive_rate,
                    AVG(monthly_income) AS average_monthly_income,
                    SUM(
                        application_date IS NULL OR channel IS NULL OR product_type IS NULL OR
                        interest_rate_tier IS NULL OR age IS NULL OR age_group IS NULL OR
                        monthly_income IS NULL OR serious_dlqin_2yrs IS NULL
                    ) AS missing_cells
                FROM loan_applications
                """
            ).fetchone()
            if profile_row is None:
                raise RuntimeError("synthetic dataset profile is unavailable")
            distributions = {
                key: self._distribution(connection, key, label)
                for key, label in _DIMENSION_LABELS.items()
            }
            preview_columns = [
                "id",
                "application_date",
                "channel",
                "product_type",
                "interest_rate_tier",
                "age_group",
                "monthly_income",
                "serious_dlqin_2yrs",
                "customer_name",
                "phone",
                "email",
            ]
            preview = connection.execute(
                """
                SELECT id, application_date, channel, product_type, interest_rate_tier,
                       age_group, monthly_income, serious_dlqin_2yrs,
                       customer_name, phone, email
                FROM loan_applications
                ORDER BY id
                LIMIT 8
                """
            ).fetchall()
        finally:
            connection.close()

        return DatasetOverview(
            name="固定种子消费信贷合成演示集",
            generator_version=DEMO_GENERATOR_VERSION,
            seed=DEMO_SEED,
            data_hash=self.data_hash,
            profile=DatasetProfile(
                row_count=int(profile_row["row_count"]),
                date_start=str(profile_row["date_start"]),
                date_end=str(profile_row["date_end"]),
                positive_count=int(profile_row["positive_count"]),
                positive_rate=round(float(profile_row["positive_rate"]), 6),
                average_monthly_income=round(float(profile_row["average_monthly_income"]), 2),
                missing_cells=int(profile_row["missing_cells"]),
            ),
            distributions=distributions,
            schema_fields=list(_SCHEMA_FIELDS),
            preview_columns=preview_columns,
            preview_rows=[mask_record(dict(row)) for row in preview],
            notices=[
                "所有记录由固定种子生成，不代表真实客户、资产或业务表现。",
                "姓名、手机号和邮箱仅用于验证脱敏，预览中始终掩码。",
                "当前不开放文件上传或生产数据库连接。",
            ],
        )

    @staticmethod
    def _distribution(
        connection: sqlite3.Connection, column: str, label: str
    ) -> list[DistributionItem]:
        rows = connection.execute(_DISTRIBUTION_QUERIES[column]).fetchall()
        total = sum(int(row["count"]) for row in rows)
        return [
            DistributionItem(
                key=str(row["value"]),
                label=f"{label} · {row['value']}",
                count=int(row["count"]),
                share=round(int(row["count"]) / total, 6) if total else 0.0,
            )
            for row in rows
        ]
