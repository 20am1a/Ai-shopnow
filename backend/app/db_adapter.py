"""Unified dual SQLite + Supabase PostgreSQL adapter.

Design principles:
- Local development and isolated pytest runs (`db_path` explicitly provided or
  `DATABASE_URL` unset) continue using zero-setup SQLite (`sqlite3`).
- Production Render deployment (`DATABASE_URL=postgresql://...` with `db_path=None`)
  connects through a pooled `psycopg3` (`psycopg_pool`) Postgres adapter with:
  - CompatRow behaving like `sqlite3.Row` (both dict-key `row["col"]` and index `row[0]`)
  - Safe placeholder translation (`?` -> `%s`, `:name` -> `%(name)s`) outside quotes
  - Schema separation (`ops` schema for legacy operations tables, `public` for commerce)
  - Database-level read-only enforcement via `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY`
"""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

from app.config import Settings, get_settings

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - optional fallback before pip install
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    ConnectionPool = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_PG_POOLS: dict[str, Any] = {}
_POOL_LOCK = threading.Lock()


class CompatRow(dict):
    """Dictionary row that also supports positional indexing (`row[0]`) like `sqlite3.Row`."""

    def __init__(self, mapping: dict[str, Any]) -> None:
        super().__init__(mapping)
        self._ordered_values = tuple(mapping.values())

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._ordered_values[key]
        return super().__getitem__(key)


def _convert_sqlite_sql_to_postgres(
    sql: str,
    *,
    named_params: bool = False,
    escape_percent: bool = True,
) -> str:
    """Translate SQLite `?` or `:name` placeholders cleanly without rewriting string literals."""
    out: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_double = False

    while i < n:
        ch = sql[i]

        if ch == "'" and not in_double:
            out.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
            i += 1
            continue

        if ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
            i += 1
            continue

        if not in_single and not in_double:
            if not named_params and ch == "?":
                out.append("%s")
                i += 1
                continue
            if named_params and ch == ":":
                # Keep Postgres `::type` casts untouched!
                if i + 1 < n and sql[i + 1] == ":":
                    out.append("::")
                    i += 2
                    continue
                if i > 0 and sql[i - 1] == ":":
                    out.append(":")
                    i += 1
                    continue
                m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", sql[i + 1 :])
                if m:
                    name = m.group(0)
                    out.append(f"%({name})s")
                    i += 1 + len(name)
                    continue
            if escape_percent and ch == "%":
                out.append("%%")
                i += 1
                continue
        elif escape_percent and ch == "%":
            out.append("%%")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _split_sql_statements(script: str) -> list[str]:
    """Split a DDL/DML script on semicolons outside string literals and comments."""
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(script)
    in_single = False
    in_double = False

    while i < n:
        ch = script[i]
        if ch == "-" and i + 1 < n and script[i + 1] == "-" and not in_single and not in_double:
            while i < n and script[i] != "\n":
                i += 1
            continue
        if ch == "'" and not in_double:
            buf.append(ch)
            if in_single and i + 1 < n and script[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_single = not in_single
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue
        if ch == ";" and not in_single and not in_double:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


class PgCursorWrapper:
    """Wrap a psycopg cursor to yield `CompatRow` results cleanly."""

    def __init__(self, raw_cursor: Any) -> None:
        self._cur = raw_cursor

    @property
    def rowcount(self) -> int:
        return int(getattr(self._cur, "rowcount", -1))

    @property
    def lastrowid(self) -> Any:
        return getattr(self._cur, "lastrowid", None)

    def fetchone(self) -> CompatRow | None:
        row = self._cur.fetchone()
        if row is None:
            return None
        return CompatRow(dict(row))

    def fetchall(self) -> list[CompatRow]:
        rows = self._cur.fetchall()
        return [CompatRow(dict(r)) for r in rows]

    def __iter__(self):
        return (CompatRow(dict(r)) for r in self._cur)


class PgConnectionWrapper:
    """Wrap a pooled psycopg3 PostgreSQL connection with SQLite-compatible methods."""

    is_postgres = True

    def __init__(
        self,
        pool: Any,
        raw_conn: Any,
        *,
        schema: str = "public",
        readonly: bool = False,
    ) -> None:
        self._pool = pool
        self._conn = raw_conn
        self._schema = schema
        self._readonly = readonly
        self._closed = False
        self._configure_session()

    def _configure_session(self) -> None:
        with self._conn.cursor() as cur:
            if self._schema and self._schema != "public":
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self._schema):
                    raise ValueError(f"Invalid Postgres schema name: {self._schema}")
                cur.execute(f"SET search_path TO {self._schema}, public")
            else:
                cur.execute("SET search_path TO public")
            if self._readonly:
                cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        self._conn.commit()

    def execute(self, sql: str, params: Any = None) -> PgCursorWrapper:
        stripped = sql.strip()
        if not stripped:
            return PgCursorWrapper(self._conn.cursor(row_factory=dict_row))
        has_dict = isinstance(params, dict)
        pg_sql = _convert_sqlite_sql_to_postgres(
            sql,
            named_params=has_dict,
            escape_percent=params is not None,
        )
        cur = self._conn.cursor(row_factory=dict_row)
        if params is None:
            cur.execute(pg_sql)
        else:
            cur.execute(pg_sql, params)
        return PgCursorWrapper(cur)

    def executemany(self, sql: str, seq_of_params: Iterable[Any]) -> None:
        params_list = list(seq_of_params)
        if not params_list:
            return
        has_dict = isinstance(params_list[0], dict)
        pg_sql = _convert_sqlite_sql_to_postgres(
            sql,
            named_params=has_dict,
            escape_percent=True,
        )
        with self._conn.cursor() as cur:
            cur.executemany(pg_sql, params_list)

    def executescript(self, script: str) -> None:
        with self._conn.cursor() as cur:
            for stmt in _split_sql_statements(script):
                cur.execute(stmt)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            # Always clear session state before returning to the shared pool
            if not self._conn.closed:
                try:
                    self._conn.rollback()
                except Exception:
                    pass
                try:
                    with self._conn.cursor() as cur:
                        if self._readonly:
                            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ WRITE")
                        cur.execute("SET search_path TO public")
                    self._conn.commit()
                except Exception:
                    pass
        finally:
            self._pool.putconn(self._conn)

    def __enter__(self) -> "PgConnectionWrapper":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            if not self._readonly:
                self.commit()


def is_postgres_conn(conn: Any) -> bool:
    """Return True if the connection wraps PostgreSQL instead of sqlite3."""
    return bool(getattr(conn, "is_postgres", False))


def should_use_postgres(
    db_path: Path | str | None = None,
    settings: Settings | None = None,
) -> bool:
    """Use Postgres when DATABASE_URL is configured and no explicit SQLite test db_path was passed."""
    if db_path is not None:
        return False
    resolved = settings or get_settings()
    dsn = resolved.database_url.strip().lower()
    return dsn.startswith("postgresql://") or dsn.startswith("postgres://")


def _validate_pg_dsn_format(dsn: str) -> None:
    """Catch unescaped '@' or bracket placeholders before libpq logs malformed host errors."""
    if "://" not in dsn:
        raise ValueError("DATABASE_URL is missing URI scheme.")
    _, rest = dsn.split("://", 1)
    authority = rest.split("/", 1)[0]
    if "[" in authority or "]" in authority:
        raise ValueError(
            "DATABASE_URL contains '[' or ']' brackets around the password. Remove the brackets in backend/.env."
        )
    if authority.count("@") > 1:
        raise ValueError(
            "DATABASE_URL contains an unencoded '@' inside the password. URL-encode '@' as '%40' "
            "or use a database password without '@' in backend/.env."
        )


def _get_or_create_pg_pool(dsn: str) -> Any:
    if psycopg is None or ConnectionPool is None:
        raise RuntimeError(
            "DATABASE_URL is configured for PostgreSQL, but psycopg / psycopg_pool is not installed."
        )
    _validate_pg_dsn_format(dsn)
    with _POOL_LOCK:
        pool = _PG_POOLS.get(dsn)
        if pool is None:
            pool_kwargs: dict[str, Any] = {
                "conninfo": dsn,
                "min_size": 1,
                "max_size": 6,
                "timeout": 20.0,
                "max_idle": 240.0,
                "kwargs": {
                    "autocommit": False,
                    "prepare_threshold": None,
                    "application_name": "ai_shopnow",
                },
            }
            if hasattr(ConnectionPool, "check_connection"):
                pool_kwargs["check"] = ConnectionPool.check_connection
            pool = ConnectionPool(**pool_kwargs)
            _PG_POOLS[dsn] = pool
        return pool


def open_postgres_connection(
    *,
    schema: str = "public",
    readonly: bool = False,
    settings: Settings | None = None,
) -> PgConnectionWrapper:
    """Borrow a pooled PostgreSQL connection configured for the requested schema and access mode."""
    resolved = settings or get_settings()
    pool = _get_or_create_pg_pool(resolved.database_url)
    raw_conn = pool.getconn()
    return PgConnectionWrapper(pool, raw_conn, schema=schema, readonly=readonly)


def close_pg_pools() -> None:
    """Cleanly close cached PostgreSQL pools on application shutdown."""
    with _POOL_LOCK:
        for pool in _PG_POOLS.values():
            try:
                pool.close()
            except Exception:
                pass
        _PG_POOLS.clear()


def get_table_column_names(conn: Any, table_name: str) -> list[str]:
    """Return ordered column names for `table_name` in either SQLite or PostgreSQL."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        raise ValueError(f"Unsafe table name: {table_name}")
    if is_postgres_conn(conn):
        rows = conn.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = ?
            ORDER BY ordinal_position
            """,
            (table_name,),
        ).fetchall()
        return [str(r[0]) for r in rows]
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return [str(r["name"]) for r in rows]


def get_table_columns(conn: Any, table_name: str) -> set[str]:
    """Return the set of column names for `table_name` cleanly."""
    return set(get_table_column_names(conn, table_name))


def table_exists(conn: Any, table_name: str) -> bool:
    """Return True if `table_name` exists in the active schema."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        return False
    if is_postgres_conn(conn):
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = current_schema() AND table_name = ?
            """,
            (table_name,),
        ).fetchone()
        return row is not None
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def sync_postgres_sequence(conn: Any, table_name: str, pk_col: str = "id") -> None:
    """Advance Postgres serial/identity sequence after explicit-ID seed inserts."""
    if not is_postgres_conn(conn):
        return
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        return
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", pk_col):
        return
    conn.execute(
        f"""
        SELECT setval(
            pg_get_serial_sequence('{table_name}', '{pk_col}'),
            COALESCE((SELECT MAX({pk_col}) FROM {table_name}), 1),
            true
        )
        """
    )


def date_lte_sql(conn: Any, left_col: str, right_col: str) -> str:
    """Return cross-dialect timestamp <= comparison SQL."""
    if is_postgres_conn(conn):
        return f"CAST(NULLIF({left_col}, '') AS TIMESTAMP) <= CAST(NULLIF({right_col}, '') AS TIMESTAMP)"
    return f"julianday({left_col}) <= julianday({right_col})"


def date_gt_sql(conn: Any, left_col: str, right_col: str) -> str:
    """Return cross-dialect timestamp > comparison SQL."""
    if is_postgres_conn(conn):
        return f"CAST(NULLIF({left_col}, '') AS TIMESTAMP) > CAST(NULLIF({right_col}, '') AS TIMESTAMP)"
    return f"julianday({left_col}) > julianday({right_col})"


def days_diff_sql(conn: Any, end_col: str, start_col: str) -> str:
    """Return fractional days between two timestamp strings in SQLite or PostgreSQL."""
    if is_postgres_conn(conn):
        return (
            f"(EXTRACT(EPOCH FROM (CAST(NULLIF({end_col}, '') AS TIMESTAMP) "
            f"- CAST(NULLIF({start_col}, '') AS TIMESTAMP))) / 86400.0)"
        )
    return f"(julianday({end_col}) - julianday({start_col}))"


def db_engine_label(conn: Any) -> str:
    """Return human-readable database engine name for diagnostics."""
    return "PostgreSQL (Supabase)" if is_postgres_conn(conn) else "SQLite"


__all__ = [
    "CompatRow",
    "PgConnectionWrapper",
    "close_pg_pools",
    "date_gt_sql",
    "date_lte_sql",
    "days_diff_sql",
    "db_engine_label",
    "get_table_column_names",
    "get_table_columns",
    "is_postgres_conn",
    "open_postgres_connection",
    "should_use_postgres",
    "sync_postgres_sequence",
    "table_exists",
]
