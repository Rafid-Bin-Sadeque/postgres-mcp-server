"""
PostgreSQL connection pool and query execution layer.
All queries are forced read-only at the connection level.
"""
import json
from decimal import Decimal
from datetime import date, datetime

import psycopg2
import psycopg2.pool
import sqlparse

import config

_pool: psycopg2.pool.ThreadedConnectionPool | None = None


def get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = psycopg2.pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=5,
            host=config.DB_HOST,
            port=config.DB_PORT,
            dbname=config.DB_NAME,
            user=config.DB_USER,
            password=config.DB_PASSWORD,
            options="-c default_transaction_read_only=on",  # enforce read-only at session level
        )
    return _pool


def _is_select_only(sql: str) -> bool:
    """Reject anything that isn't a single SELECT statement."""
    statements = sqlparse.parse(sql.strip())
    if len(statements) != 1:
        return False
    stmt = statements[0]
    stmt_type = stmt.get_type()
    return stmt_type == "SELECT"


def _serialize(value):
    """Make psycopg2 row values JSON-serializable."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def run_query(sql: str) -> dict:
    """
    Execute a read-only SELECT and return {"columns": [...], "rows": [...], "row_count": N}.
    Raises ValueError for non-SELECT or schema violations.
    """
    if not _is_select_only(sql):
        raise ValueError("Only SELECT statements are allowed.")

    pool = get_pool()
    conn = pool.getconn()
    try:
        conn.set_session(readonly=True, autocommit=True)
        with conn.cursor() as cur:
            cur.execute(f"SET statement_timeout = '{config.QUERY_TIMEOUT * 1000}'")
            cur.execute(sql)
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchmany(config.MAX_ROWS)
            rows_serialized = [
                [_serialize(v) for v in row] for row in rows
            ]
            return {
                "columns": columns,
                "rows": rows_serialized,
                "row_count": len(rows_serialized),
                "truncated": cur.rowcount > config.MAX_ROWS if cur.rowcount != -1 else False,
            }
    finally:
        pool.putconn(conn)


def get_tables(schema: str) -> list[dict]:
    result = run_query(f"""
        SELECT table_name, table_type
        FROM information_schema.tables
        WHERE table_schema = '{schema}'
        ORDER BY table_name
    """)
    return [{"table": r[0], "type": r[1]} for r in result["rows"]]


def describe_table(table: str, schema: str) -> list[dict]:
    result = run_query(f"""
        SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = '{schema}' AND table_name = '{table}'
        ORDER BY ordinal_position
    """)
    return [
        {"column": r[0], "type": r[1], "nullable": r[2], "default": r[3]}
        for r in result["rows"]
    ]
