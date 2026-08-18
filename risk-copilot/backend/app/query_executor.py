"""Read-only SQLite execution with authorizer, deadline and output limits."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .catalog import DatasetCatalog
from .masking import mask_record
from .query_compiler import CompiledQuery


class QueryExecutionError(RuntimeError):
    def __init__(self, reason_code: str, safe_message: str) -> None:
        super().__init__(safe_message)
        self.reason_code = reason_code
        self.safe_message = safe_message


@dataclass(frozen=True, slots=True)
class ExecutionOutcome:
    columns: tuple[str, ...]
    rows: tuple[dict[str, object], ...]
    truncated: bool
    duration_ms: int


class ReadOnlySQLiteExecutor:
    def __init__(
        self,
        database_path: Path,
        catalog: DatasetCatalog,
        timeout_ms: int,
        max_rows: int,
        max_response_bytes: int,
    ) -> None:
        self.database_path = database_path.resolve(strict=True)
        self.catalog = catalog
        self.timeout_ms = timeout_ms
        self.max_rows = max_rows
        self.max_response_bytes = max_response_bytes

    def _authorizer(
        self,
        action: int,
        argument_one: str | None,
        argument_two: str | None,
        _database_name: str | None,
        _trigger_name: str | None,
    ) -> int:
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            table = argument_one or ""
            column = argument_two or ""
            if table == self.catalog.table and (
                not column or column in self.catalog.readable_columns
            ):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION:
            function_name = (argument_two or argument_one or "").lower()
            if function_name in self.catalog.allowed_functions:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        if hasattr(sqlite3, "SQLITE_RECURSIVE") and action == sqlite3.SQLITE_RECURSIVE:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_DENY

    def execute(self, compiled: CompiledQuery) -> ExecutionOutcome:
        started = time.monotonic()
        deadline = started + self.timeout_ms / 1_000
        uri = f"{self.database_path.as_uri()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        try:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.set_authorizer(self._authorizer)
            connection.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 500)
            cursor = connection.execute(compiled.sql, compiled.parameters)
            columns = tuple(item[0] for item in (cursor.description or ()))
            if columns != compiled.output_columns:
                raise QueryExecutionError(
                    "result_contract_mismatch", "查询结果列与已批准计划不一致。"
                )

            rows: list[dict[str, object]] = []
            response_bytes = 0
            truncated = False
            while True:
                raw = cursor.fetchone()
                if raw is None:
                    break
                if len(rows) >= self.max_rows:
                    truncated = True
                    break
                record = mask_record(dict(zip(columns, raw, strict=True)))
                encoded_size = len(
                    json.dumps(
                        record, ensure_ascii=False, separators=(",", ":"), default=str
                    ).encode()
                )
                if response_bytes + encoded_size > self.max_response_bytes:
                    truncated = True
                    break
                response_bytes += encoded_size
                rows.append(record)
        except QueryExecutionError:
            raise
        except sqlite3.DatabaseError as exc:
            if "interrupted" in str(exc).lower() or time.monotonic() > deadline:
                raise QueryExecutionError(
                    "query_timeout", "查询超过安全执行时限，已终止。"
                ) from exc
            raise QueryExecutionError("query_rejected", "查询被只读执行策略拒绝。") from exc
        finally:
            connection.close()
        duration_ms = max(0, round((time.monotonic() - started) * 1_000))
        return ExecutionOutcome(
            columns=columns,
            rows=tuple(rows),
            truncated=truncated,
            duration_ms=duration_ms,
        )
