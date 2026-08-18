"""Create the deterministic synthetic demo database without starting the API."""

from __future__ import annotations

from backend.app.config import Settings
from backend.app.demo_data import ensure_demo_database

if __name__ == "__main__":
    settings = Settings.from_env()
    created = ensure_demo_database(settings.demo_db_path)
    print(f"Synthetic demo database ready: {created}")
