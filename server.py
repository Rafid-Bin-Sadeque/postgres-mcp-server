"""
PostgreSQL MCP Server
Exposes read-only database tools for Claude / any MCP-compatible LLM client.

Tools
-----
list_schemas        → available schemas
list_tables         → tables in a schema
describe_table      → column definitions for a table
execute_query       → run a SELECT and get back JSON results
get_sample_rows     → quick look at real data in a table

Resources
---------
mart-docs://<filename>  → serves mart markdown documentation files
"""
import json
import os
import pathlib

from dotenv import load_dotenv
load_dotenv(pathlib.Path(__file__).parent / ".env")

from mcp.server.fastmcp import FastMCP

import config
import db

mcp = FastMCP(
    "postgres-mcp",
    instructions=(
        "You have read-only access to the analytics PostgreSQL database. "
        "Use list_schemas → list_tables → describe_table to understand the schema, "
        "then execute_query to answer data questions. "
        "Only SELECT queries are permitted except db user or PII data information "
        "Row results are capped at " + str(config.MAX_ROWS) + " rows."
    ),
)


# ── Tools ──────────────────────────────────────────────────────────────────────

@mcp.tool()
def list_schemas() -> str:
    """List all queryable schemas in the database."""
    result = db.run_query(
        "SELECT schema_name FROM information_schema.schemata ORDER BY schema_name"
    )
    schemas = [r[0] for r in result["rows"] if r[0] in config.ALLOWED_SCHEMAS]
    return json.dumps(schemas)


@mcp.tool()
def list_tables(schema: str = "public") -> str:
    """
    List tables and views in a schema.

    Args:
        schema: The schema name (e.g. 'public', 'marts', 'reporting').
    """
    if schema not in config.ALLOWED_SCHEMAS:
        return json.dumps({"error": f"Schema '{schema}' is not in the allowed list."})
    tables = db.get_tables(schema)
    return json.dumps(tables)


@mcp.tool()
def describe_table(table: str, schema: str = "public") -> str:
    """
    Return column names, data types, and nullability for a table.

    Args:
        table:  Table name.
        schema: Schema name (default 'public').
    """
    if schema not in config.ALLOWED_SCHEMAS:
        return json.dumps({"error": f"Schema '{schema}' is not allowed."})
    columns = db.describe_table(table, schema)
    return json.dumps(columns)


@mcp.tool()
def execute_query(sql: str) -> str:
    """
    Execute a read-only SELECT query and return results as JSON.

    Results are capped at MAX_ROWS rows. Only SELECT statements are accepted —
    any attempt to run INSERT/UPDATE/DELETE/DDL will be rejected.

    Args:
        sql: A valid PostgreSQL SELECT statement.
    """
    try:
        result = db.run_query(sql)
        return json.dumps(result)
    except ValueError as e:
        return json.dumps({"error": str(e)})
    except Exception as e:
        return json.dumps({"error": f"Query failed: {str(e)}"})


@mcp.tool()
def get_sample_rows(table: str, schema: str = "public", limit: int = 5) -> str:
    """
    Return a small sample of rows from a table — useful for understanding data shape.

    Args:
        table:  Table name.
        schema: Schema name (default 'public').
        limit:  Number of rows to return (max 20).
    """
    if schema not in config.ALLOWED_SCHEMAS:
        return json.dumps({"error": f"Schema '{schema}' is not allowed."})
    limit = min(limit, 20)
    sql = f'SELECT * FROM "{schema}"."{table}" LIMIT {limit}'
    try:
        result = db.run_query(sql)
        return json.dumps(result)
    except Exception as e:
        return json.dumps({"error": str(e)})


# ── Resources (mart documentation markdown files) ──────────────────────────────

def _mart_docs_path() -> pathlib.Path:
    return pathlib.Path(config.MART_DOCS_DIR).expanduser().resolve()


@mcp.resource("mart-docs://list")
def list_mart_docs() -> str:
    """List all available mart documentation files."""
    docs_dir = _mart_docs_path()
    if not docs_dir.exists():
        return "No mart_docs directory found."
    files = sorted(docs_dir.glob("*.md"))
    return json.dumps([f.name for f in files])


@mcp.resource("mart-docs://{filename}")
def get_mart_doc(filename: str) -> str:
    """
    Return the contents of a mart markdown documentation file.

    Args:
        filename: The .md filename (e.g. 'revenue_mart.md').
    """
    docs_dir = _mart_docs_path()
    target = (docs_dir / filename).resolve()

    # Prevent path traversal outside mart_docs dir
    if not str(target).startswith(str(docs_dir)):
        return "Access denied."

    if not target.exists():
        return f"File '{filename}' not found."

    return target.read_text(encoding="utf-8")


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(transport="stdio")  # Claude Desktop / Claude Code use stdio transport
