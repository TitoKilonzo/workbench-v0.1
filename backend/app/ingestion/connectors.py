"""Read-only imports from PostgreSQL and MySQL."""

import ipaddress
import socket
import ssl
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import polars as pl
import psycopg
import pymysql
import pymysql.cursors

from app.core.config import get_settings
from app.ingestion.readers import IngestionError

TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Target:
    kind: str  # "postgresql" or "mysql"
    host: str
    port: int
    database: str
    username: str
    password: str
    use_tls: bool


def _addresses(host: str) -> set[str]:
    try:
        return {str(item[4][0]) for item in socket.getaddrinfo(host, None)}
    except OSError:
        return set()


def check_host(host: str) -> str:
    """Reject the server itself and the workbench's own services. Returns the address."""
    found = _addresses(host)
    if not found:
        raise IngestionError(f"cannot resolve host '{host}'")
    settings = get_settings()
    if not settings.allow_local_connections:
        blocked: set[str] = set()
        for name in settings.blocked_db_hosts.split(","):
            blocked |= _addresses(name.strip()) if name.strip() else set()
        for text in found:
            address = ipaddress.ip_address(text.split("%")[0])
            if (address.is_loopback or address.is_link_local or address.is_unspecified
                    or address.is_multicast or text in blocked):
                raise IngestionError(f"connections to '{host}' are not allowed")
    # The caller connects to this exact address, so DNS cannot change in between.
    return sorted(found)[0]


def _plain(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    return str(value)


def _frame(names: list[str], rows: Sequence[Sequence[Any]]) -> pl.DataFrame:
    if len(names) != len(set(names)):
        raise IngestionError("the query returns duplicate column names; add aliases")
    columns = {name: [_plain(row[i]) for row in rows] for i, name in enumerate(names)}
    try:
        return pl.DataFrame(
            [pl.Series(name, values, strict=False) for name, values in columns.items()])
    except Exception as error:
        raise IngestionError(f"could not convert the result: {error}") from error


def _check_size(rows: Sequence[Any]) -> None:
    maximum = get_settings().max_import_rows
    if len(rows) > maximum:
        raise IngestionError(f"query returns more than {maximum:,} rows; narrow it")


def _postgres(target: Target, address: str, query: str) -> pl.DataFrame:
    with psycopg.connect(
        host=target.host, hostaddr=address, port=target.port, dbname=target.database,
        user=target.username, password=target.password, connect_timeout=10,
        sslmode="require" if target.use_tls else "prefer",
    ) as connection:
        connection.read_only = True
        connection.execute(f"SET statement_timeout = {TIMEOUT_SECONDS * 1000}")
        # A server-side cursor accepts a single query and streams its rows.
        with connection.cursor(name="workbench_import") as cursor:
            cursor.execute(query.encode())
            rows = cursor.fetchmany(get_settings().max_import_rows + 1)
            names = [item.name for item in cursor.description or []]
    _check_size(rows)
    return _frame(names, rows)


def _mysql(target: Target, address: str, query: str) -> pl.DataFrame:
    # Certificate hostname checks need the name; plain connections use the address.
    connection = pymysql.connect(
        host=target.host if target.use_tls else address, port=target.port,
        database=target.database, user=target.username, password=target.password,
        connect_timeout=10, read_timeout=TIMEOUT_SECONDS, charset="utf8mb4",
        ssl=ssl.create_default_context() if target.use_tls else None,
        cursorclass=pymysql.cursors.SSCursor,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            cursor.execute("START TRANSACTION")
            cursor.execute(query)
            rows = cursor.fetchmany(get_settings().max_import_rows + 1)
            names = [item[0] for item in cursor.description or []]
            _check_size(rows)
    finally:
        connection.close()
    return _frame(names, rows)


def fetch(target: Target, query: str) -> pl.DataFrame:
    words = query.strip().split(None, 1)
    if not words or words[0].lower() not in ("select", "with"):
        raise IngestionError("only SELECT queries can be imported")
    address = check_host(target.host)
    reader = _postgres if target.kind == "postgresql" else _mysql
    try:
        frame = reader(target, address, query.strip().rstrip(";"))
    except (psycopg.Error, pymysql.MySQLError, OSError) as error:
        raise IngestionError(f"database error: {error}") from error
    if frame.width == 0:
        raise IngestionError("the query returned no columns")
    return frame
