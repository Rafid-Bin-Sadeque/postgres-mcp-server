"""
PostgreSQL MCP Server
Exposes read-only database tools and knowledge base for Claude.

Tools
-----
list_schemas            → available schemas
list_tables             → tables in a schema
describe_table          → column definitions for a table
execute_query           → run a SELECT and get back JSON results
get_sample_rows         → quick look at real data in a table
list_knowledge_files    → browse the knowledge hub (metrics, recipes, business context, etc.)
get_knowledge_file      → read any file from the knowledge hub by path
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
    host=os.environ.get("MCP_HOST", "0.0.0.0"),
    port=int(os.environ.get("MCP_PORT", "9000")),
    instructions=(
        "You have read-only access to the analytics PostgreSQL database and a knowledge base. "
        "For business questions: use list_knowledge_files to browse the knowledge hub, "
        "get_knowledge_file to read relevant docs (metrics definitions, recipes, business context), "
        "then execute_query to fetch the actual data. "
        "For schema exploration: use list_schemas → list_tables → describe_table. "
        "Only SELECT queries are permitted. Row results are capped at " + str(config.MAX_ROWS) + " rows."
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


# ── Knowledge base tools ───────────────────────────────────────────────────────

def _knowledge_path() -> pathlib.Path:
    return pathlib.Path(config.MART_DOCS_DIR).expanduser().resolve()


@mcp.tool()
def list_knowledge_files(folder: str = "") -> str:
    """
    List knowledge base files. Browse by folder or list everything.

    Available folders: metrics, recipes, business-context, architecture, frameworks, marts.
    Leave folder empty to list all files.

    Args:
        folder: Subfolder to browse (e.g. 'metrics', 'recipes', 'business-context').
    """
    base = _knowledge_path()
    if not base.exists():
        return json.dumps({"error": "Knowledge base directory not found."})
    search_root = (base / folder).resolve() if folder else base
    if not str(search_root).startswith(str(base)):
        return json.dumps({"error": "Access denied."})
    files = sorted(search_root.rglob("*.md"))
    return json.dumps([str(f.relative_to(base)) for f in files])


@mcp.tool()
def get_knowledge_file(filepath: str) -> str:
    """
    Read a knowledge base file by its path.

    Args:
        filepath: Relative path from list_knowledge_files
                  (e.g. 'metrics/metric_total_revenue.md',
                   'recipes/recipe_daily_operations.md',
                   'business-context/glossary_prop_trading.md').
    """
    base = _knowledge_path()
    target = (base / filepath).resolve()
    if not str(target).startswith(str(base)):
        return "Access denied."
    if not target.exists():
        return f"File '{filepath}' not found."
    return target.read_text(encoding="utf-8")


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "sse")
    mcp.run(transport=transport)