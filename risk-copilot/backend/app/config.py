"""Environment-backed settings with conservative local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _runtime_from_env(project_dir: Path) -> Path:
    raw = os.getenv("RISK_COPILOT_RUNTIME_DIR", "").strip()
    if not raw:
        return (project_dir / "runtime").resolve()
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    return candidate.resolve()


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime settings.

    A Settings object can be supplied directly in tests, avoiding global environment mutation.
    """

    runtime_dir: Path
    api_token: str | None = None
    allowed_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    )
    preview_ttl_seconds: int = 300
    query_timeout_ms: int = 1_500
    max_rows: int = 200
    max_response_bytes: int = 262_144

    def __post_init__(self) -> None:
        object.__setattr__(self, "runtime_dir", self.runtime_dir.expanduser().resolve())
        if self.api_token is not None and len(self.api_token) < 24:
            raise ValueError("RISK_COPILOT_API_TOKEN must contain at least 24 characters")
        if not 30 <= self.preview_ttl_seconds <= 900:
            raise ValueError("preview_ttl_seconds must be between 30 and 900")
        if not 100 <= self.query_timeout_ms <= 10_000:
            raise ValueError("query_timeout_ms must be between 100 and 10000")
        if not 1 <= self.max_rows <= 1_000:
            raise ValueError("max_rows must be between 1 and 1000")
        if not 4_096 <= self.max_response_bytes <= 2_097_152:
            raise ValueError("max_response_bytes must be between 4096 and 2097152")

    @property
    def app_db_path(self) -> Path:
        return self.runtime_dir / "risk_copilot_app.db"

    @property
    def demo_db_path(self) -> Path:
        return self.runtime_dir / "synthetic_credit_v1.db"

    @property
    def audit_key_path(self) -> Path:
        return self.runtime_dir / "secrets" / "audit_hmac.key"

    @classmethod
    def from_env(cls) -> Settings:
        project_dir = Path(__file__).resolve().parents[2]
        origins_raw = os.getenv(
            "RISK_COPILOT_ALLOWED_ORIGINS",
            "http://127.0.0.1:5173,http://localhost:5173",
        )
        origins = tuple(origin.strip() for origin in origins_raw.split(",") if origin.strip())
        token = os.getenv("RISK_COPILOT_API_TOKEN") or None
        return cls(
            runtime_dir=_runtime_from_env(project_dir),
            api_token=token,
            allowed_origins=origins,
            preview_ttl_seconds=_bounded_int("RISK_COPILOT_PREVIEW_TTL_SECONDS", 300, 30, 900),
            query_timeout_ms=_bounded_int("RISK_COPILOT_QUERY_TIMEOUT_MS", 1_500, 100, 10_000),
            max_rows=_bounded_int("RISK_COPILOT_MAX_ROWS", 200, 1, 1_000),
            max_response_bytes=_bounded_int(
                "RISK_COPILOT_MAX_RESPONSE_BYTES", 262_144, 4_096, 2_097_152
            ),
        )
