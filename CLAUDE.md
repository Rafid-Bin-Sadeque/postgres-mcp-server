# PostgreSQL MCP Server — Project Context

## What this project is
A custom MCP (Model Context Protocol) server that gives Claude read-only access to a PostgreSQL analytics database. Built for an AI team's management chatbot that answers business questions like "what was yesterday's revenue?".

## How it works (critical mental model)
Claude does NOT execute SQL directly. The flow is:
1. User asks a natural-language question
2. Claude calls a tool (e.g. `execute_query`) via MCP protocol over stdio (or SSE for team deployments)
3. THIS server runs the SQL against Postgres and returns JSON
4. Claude reads the JSON and formats the answer

Claude = reasoning layer. MCP server = execution layer. Postgres = data layer.
Claude never sees DB credentials at any point.

## Project structure
```
mcp_server/
├── CLAUDE.md                  ← you are here (shared context)
├── INSTRUCTIONS.md            ← step-by-step setup guide
├── server.py                  ← root copy (active local dev server)
├── db.py
├── config.py
├── requirements.txt
├── setup.sh
├── .env                       ← real credentials (gitignored, never commit)
├── .venv/                     ← local virtualenv
├── mart_docs/                 ← drop mart .md files here (local)
├── local_mcp/                 ← reference copy for local deployment
│   ├── server.py              ← stdio transport (Claude Desktop manages process)
│   ├── db.py
│   ├── config.py
│   ├── requirements.txt
│   ├── setup.sh
│   ├── .env.example           ← MCP_TRANSPORT=stdio
│   ├── mart_docs/
│   └── claude_desktop_config.json  ← paste into ~/Library/.../Claude/
└── cloud_mcp/                 ← deploy this folder to EC2
    ├── server.py              ← SSE transport (runs as persistent process)
    ├── db.py
    ├── config.py
    ├── requirements.txt
    ├── setup.sh
    ├── .env.example           ← MCP_TRANSPORT=sse
    ├── mart_docs/             ← drop mart .md files here (cloud)
    └── claude_desktop_config.json  ← team pastes this (just a URL, no creds)
```

## Credential strategy (current: local dev)
`.env` is loaded inside `server.py` itself via `load_dotenv()` — so `claude_desktop_config.json` only needs:
```json
{
  "mcpServers": {
    "postgres-analytics": {
      "command": "/Users/<your-username>/Desktop/mcp_server/.venv/bin/python",
      "args": ["/Users/<your-username>/Desktop/mcp_server/server.py"]
    }
  }
}
```
No `env` block, no credentials visible in Claude Desktop settings.

## Safety layers
1. `default_transaction_read_only=on` on the Postgres connection (session-level)
2. `sqlparse` rejects any non-SELECT or multi-statement SQL before it reaches DB
3. `MAX_ROWS` cap (default 500) to protect Claude context window
4. `QUERY_TIMEOUT` (default 30s) to kill runaway queries
5. `ALLOWED_SCHEMAS` allowlist — Claude cannot reach schemas outside this list

## Key config (all via env vars in .env)
| Var | Default | Purpose |
|-----|---------|---------|
| DB_HOST/PORT/NAME/USER/PASSWORD | — | Postgres connection |
| ALLOWED_SCHEMAS | public,marts,reporting | Schema allowlist |
| MAX_ROWS | 500 | Row cap per query |
| QUERY_TIMEOUT | 30 | Seconds before query is killed |
| MART_DOCS_DIR | ./mart_docs | Path to .md documentation files |
| MCP_TRANSPORT | stdio | Set to `sse` for team/shared deployment |
| MCP_HOST | 0.0.0.0 | SSE bind host (only used when MCP_TRANSPORT=sse) |
| MCP_PORT | 8000 | SSE port (only used when MCP_TRANSPORT=sse) |

## Tools exposed to Claude
- `list_schemas` — list allowed schemas
- `list_tables(schema)` — tables/views in a schema
- `describe_table(table, schema)` — column names and types
- `execute_query(sql)` — run a SELECT, returns JSON
- `get_sample_rows(table, schema, limit)` — data preview

## Resources exposed to Claude
- `mart-docs://list` — list available mart doc files
- `mart-docs://{filename}` — read a mart .md file (schema + example queries)
Note: scheme uses hyphen (`mart-docs`) not underscore — underscores are invalid in URI schemes (RFC 3986).

## Mart docs convention
Drop `.md` files into `mart_docs/`. Each file should describe:
- Which schema/table it documents
- Column definitions
- Example SQL queries for common business questions
- Refresh cadence

## DB user setup (least privilege)
```sql
CREATE USER readonly_user WITH PASSWORD '...';
GRANT CONNECT ON DATABASE analytics TO readonly_user;
GRANT USAGE ON SCHEMA marts, reporting, public TO readonly_user;
GRANT SELECT ON ALL TABLES IN SCHEMA marts TO readonly_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA marts GRANT SELECT ON TABLES TO readonly_user;
```

## Team deployment plan (not yet implemented)
When moving from local dev to a shared internal service:

**Architecture:**
```
Everyone's Claude Desktop
       ↓  HTTP (internal network)
One shared MCP server  (internal VM/server)
       ↓  psycopg2
PostgreSQL DB
```

**Server side:** Set `MCP_TRANSPORT=sse` in `.env`, update `server.py` entry point to branch on this env var and call `mcp.run(transport="sse", host=host, port=port)`.

**Each team member's `claude_desktop_config.json`** (no credentials, no local setup):
```json
{
  "mcpServers": {
    "postgres-analytics": {
      "url": "http://your-internal-server-ip:8000/sse"
    }
  }
}
```

Credentials live only on the shared server. No Python/venv needed on team members' machines.

## Known issues fixed
- `mart_docs://` URI scheme caused pydantic `ValidationError` — underscores not allowed in URI schemes. Fixed to `mart-docs://`.
- macOS blocked shell script (`start_server.sh`) when used as `command` in Claude Desktop config due to sandbox restrictions on the Desktop folder. Fixed by loading `.env` inside `server.py` directly and using the Python binary as the command.
- `"command": "python"` fails in Claude Desktop (clean env, no PATH). Must use full absolute path to venv Python.

## Transport
Currently: `stdio` — Claude Desktop manages the process lifecycle (starts on launch, stops on quit). Do not run `server.py` manually when using Claude Desktop.
Future: `sse` for shared team server.
