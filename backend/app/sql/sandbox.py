"""Run user SQL in a throwaway DuckDB database with no file or network access."""

import threading
from pathlib import Path
from typing import Any

import duckdb

from app.core.serialize import clean

MAX_ROWS = 500


class SqlError(Exception):
    """The query was rejected or failed."""


def run_sql(query: str, tables: dict[str, Path], timeout_seconds: float = 20,
            memory_limit: str = "512MB") -> dict[str, Any]:
    try:
        statements = duckdb.extract_statements(query)
    except duckdb.Error as error:
        raise SqlError(str(error)) from error
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise SqlError("only a single SELECT statement is allowed")

    connection = duckdb.connect(
        ":memory:", config={"memory_limit": memory_limit, "threads": "2"})
    try:
        for name, path in tables.items():
            quoted = name.replace('"', '""')
            source = str(path).replace("'", "''")
            connection.execute(
                f"CREATE TABLE \"{quoted}\" AS SELECT * FROM read_parquet('{source}')")
        # Applied after loading: the user query cannot reach anything outside.
        connection.execute("SET enable_external_access = false")
        connection.execute("SET lock_configuration = true")
        timer = threading.Timer(timeout_seconds, connection.interrupt)
        timer.start()
        try:
            cursor = connection.execute(query)
            columns = [item[0] for item in cursor.description or []]
            rows = cursor.fetchmany(MAX_ROWS + 1)
        finally:
            timer.cancel()
    except duckdb.InterruptException as error:
        raise SqlError(f"query exceeded {timeout_seconds:g} seconds") from error
    except duckdb.Error as error:
        raise SqlError(str(error)) from error
    finally:
        connection.close()
    return {
        "columns": columns,
        "rows": [[clean(v) for v in row] for row in rows[:MAX_ROWS]],
        "truncated": len(rows) > MAX_ROWS,
    }
