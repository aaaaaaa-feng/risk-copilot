"""Create a reproducible synthetic dataset for local demonstrations only."""

from __future__ import annotations

import os
import random
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

DEMO_GENERATOR_VERSION = "synthetic-credit-v1"
DEMO_SEED = 42
DEMO_ROWS = 1_440


class DemoDataIntegrityError(RuntimeError):
    """Raised when a file labelled as synthetic does not match the demo contract."""


def validate_demo_database(path: Path) -> None:
    resolved = path.resolve(strict=True)
    connection = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True)
    try:
        table_rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
        tables = {str(row[0]) for row in table_rows}
        if tables != {"demo_metadata", "loan_applications"}:
            raise DemoDataIntegrityError("demo database contains an unexpected table set")
        metadata = dict(connection.execute("SELECT key, value FROM demo_metadata").fetchall())
        aggregate = connection.execute(
            "SELECT COUNT(*), MIN(is_synthetic), MAX(is_synthetic) FROM loan_applications"
        ).fetchone()
    except sqlite3.DatabaseError as exc:
        raise DemoDataIntegrityError("demo database cannot be validated") from exc
    finally:
        connection.close()
    if metadata.get("generator_version") != DEMO_GENERATOR_VERSION:
        raise DemoDataIntegrityError("demo generator version does not match")
    if metadata.get("seed") != str(DEMO_SEED):
        raise DemoDataIntegrityError("demo seed does not match")
    if metadata.get("classification") != "SYNTHETIC_DEMO_ONLY":
        raise DemoDataIntegrityError("demo classification is missing")
    if aggregate != (DEMO_ROWS, 1, 1):
        raise DemoDataIntegrityError("demo rows are missing or not explicitly synthetic")


def _age_group(age: int) -> str:
    if age <= 30:
        return "22-30"
    if age <= 40:
        return "31-40"
    if age <= 50:
        return "41-50"
    if age <= 60:
        return "51-60"
    return "60+"


def _rows() -> list[tuple[object, ...]]:
    # Deliberately reproducible synthetic data; this RNG is not used for security tokens.
    rng = random.Random(DEMO_SEED)  # noqa: S311
    start = date(2025, 1, 1)
    channels = ("APP", "Web", "小程序", "线下")
    products = ("现金贷", "消费分期", "信用卡")
    tiers = ("12%", "18%", "24%")
    surnames = ("张", "李", "王", "赵", "陈", "刘")

    records: list[tuple[object, ...]] = []
    for index in range(1, DEMO_ROWS + 1):
        age = rng.randint(22, 70)
        income = round(max(2_000.0, rng.gauss(12_000.0, 4_500.0)), 2)
        channel = rng.choice(channels)
        product = rng.choice(products)
        tier = rng.choices(tiers, weights=(30, 50, 20), k=1)[0]
        application_date = start + timedelta(days=rng.randrange(365))
        tier_risk = {"12%": 0.02, "18%": 0.055, "24%": 0.11}[tier]
        age_risk = 0.025 if age < 26 else (0.015 if age > 60 else 0.0)
        income_relief = min(income / 250_000.0, 0.025)
        probability = max(0.005, min(0.35, tier_risk + age_risk - income_relief))
        bad = 1 if rng.random() < probability else 0
        suffix = f"{index:04d}"
        records.append(
            (
                index,
                application_date.isoformat(),
                channel,
                product,
                tier,
                age,
                _age_group(age),
                income,
                bad,
                f"{rng.choice(surnames)}演示{suffix[-2:]}",
                f"1380000{suffix}",
                f"demo{suffix}@example.invalid",
                1,
            )
        )
    return records


def ensure_demo_database(path: Path) -> Path:
    """Create the immutable demo source once using an atomic rename."""

    path = path.expanduser()
    if path.is_symlink():
        raise DemoDataIntegrityError("demo database must not be a symbolic link")
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        validate_demo_database(path)
        return path

    descriptor, temporary_name = tempfile.mkstemp(
        prefix="synthetic-credit-", suffix=".db.tmp", dir=path.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        connection = sqlite3.connect(temporary)
        try:
            connection.executescript(
                """
                CREATE TABLE demo_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE loan_applications (
                    id INTEGER PRIMARY KEY,
                    application_date TEXT NOT NULL,
                    channel TEXT NOT NULL CHECK (channel IN ('APP', 'Web', '小程序', '线下')),
                    product_type TEXT NOT NULL,
                    interest_rate_tier TEXT NOT NULL,
                    age INTEGER NOT NULL CHECK (age BETWEEN 22 AND 70),
                    age_group TEXT NOT NULL,
                    monthly_income REAL NOT NULL CHECK (monthly_income >= 0),
                    serious_dlqin_2yrs INTEGER NOT NULL CHECK (serious_dlqin_2yrs IN (0, 1)),
                    customer_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    email TEXT NOT NULL,
                    is_synthetic INTEGER NOT NULL CHECK (is_synthetic = 1)
                );

                CREATE INDEX idx_demo_application_date
                    ON loan_applications(application_date);
                CREATE INDEX idx_demo_channel
                    ON loan_applications(channel);
                CREATE INDEX idx_demo_rate_tier
                    ON loan_applications(interest_rate_tier);
                """
            )
            connection.executemany(
                "INSERT INTO demo_metadata(key, value) VALUES (?, ?)",
                (
                    ("generator_version", DEMO_GENERATOR_VERSION),
                    ("seed", str(DEMO_SEED)),
                    ("classification", "SYNTHETIC_DEMO_ONLY"),
                ),
            )
            connection.executemany(
                """
                INSERT INTO loan_applications(
                    id, application_date, channel, product_type, interest_rate_tier,
                    age, age_group, monthly_income, serious_dlqin_2yrs,
                    customer_name, phone, email, is_synthetic
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                _rows(),
            )
            connection.commit()
        finally:
            connection.close()
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    validate_demo_database(path)
    return path
