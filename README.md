# PostgreSQL MCP Server

A custom [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that gives Claude read-only access to a PostgreSQL analytics database and a business knowledge base.

Built for internal AI chatbot use — management asks Claude business questions ("What was yesterday's revenue?") and Claude queries the database to answer them.

---

## How It Works

```
User (Claude Desktop)
        │  HTTPS
        ▼
Nginx  (your-mcp-domain.com)
        │  proxy_pass localhost:9000/mcp
        ▼
Python MCP Server  (port 9000)
        │  psycopg2
        ▼
PostgreSQL Database
```

Claude never executes SQL directly or sees DB credentials. The MCP server is the only layer that connects to the database.

---

## Tools Available to Claude

| Tool | Description |
|------|-------------|
| `list_schemas` | List allowed database schemas |
| `list_tables` | List tables/views in a schema |
| `describe_table` | Get column names and types for a table |
| `execute_query` | Run a read-only SELECT query |
| `get_sample_rows` | Preview rows from a table |
| `list_knowledge_files` | Browse the knowledge base (metrics, recipes, business context) |
| `get_knowledge_file` | Read a specific knowledge base file |

---

## Project Structure

```
mcp_server/
├── README.md
├── CLAUDE.md               # Context for Claude Code sessions
├── INSTRUCTIONS.md         # Step-by-step setup guide
├── NETWORK_FLOW.md         # Full networking explanation
├── server.py               # Active local dev server
├── db.py                   # DB connection pool + query execution
├── config.py               # Config from environment variables
├── requirements.txt        # Python dependencies
├── setup.sh                # One-command install script
├── .env.example            # Credential template (copy to .env)
├── local_mcp/              # Local Claude Desktop setup
│   ├── claude_desktop_config.json
│   └── .env.example        # MCP_TRANSPORT=stdio
└── cloud_mcp/              # Deploy this folder to EC2
    ├── server.py           # SSE/streamable-http transport
    ├── db.py
    ├── config.py
    ├── requirements.txt
    ├── setup.sh
    ├── .env.example        # MCP_TRANSPORT=streamable-http
    └── claude_desktop_config.json
```

> `mart_docs/` and `knowledge/` are excluded from version control — add your own business docs locally.

---

## Safety

1. **Read-only DB session** — `default_transaction_read_only=on` at the connection level
2. **SELECT-only enforcement** — `sqlparse` rejects any non-SELECT or multi-statement SQL
3. **Row cap** — `MAX_ROWS=500` prevents large result sets from overwhelming Claude
4. **Query timeout** — `QUERY_TIMEOUT=30s` kills slow queries
5. **Schema allowlist** — `ALLOWED_SCHEMAS` restricts which schemas Claude can see
6. **Credentials never exposed** — `.env` is on the server only, never in the Claude config

---

## Local Setup

```bash
# 1. Clone the repo
git clone <repo-url>
cd mcp_server

# 2. Install dependencies
./setup.sh

# 3. Add credentials
cp .env.example .env
# Fill in DB_HOST, DB_NAME, DB_USER, DB_PASSWORD

# 4. Add your knowledge base
cp -r /path/to/knowledge ./knowledge

# 5. Register with Claude Desktop
# Copy contents of local_mcp/claude_desktop_config.json into:
# ~/Library/Application Support/Claude/claude_desktop_config.json

# 6. Restart Claude Desktop
```

---

## EC2 / Cloud Deployment

```bash
# Copy cloud_mcp folder to EC2
scp -r cloud_mcp user@your-ec2-ip:~/mcp_server

# SSH in and set up
ssh your-ec2
cd ~/mcp_server
cp .env.example .env
nano .env   # Fill in credentials + MCP_TRANSPORT=streamable-http

# Copy knowledge base
scp -r /path/to/knowledge user@your-ec2-ip:~/mcp_server/knowledge

# Install and run
./setup.sh
nohup .venv/bin/python server.py > server.log 2>&1 &
```

**Nginx config** (`/etc/nginx/sites-available/your-domain`):
```nginx
location / {
    proxy_pass http://localhost:9000/mcp;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection '';
    proxy_buffering off;
    proxy_cache off;
}
```

**Team Claude Desktop config** (no credentials, just a URL):
```json
{
  "mcpServers": {
    "postgres-analytics": {
      "url": "https://<your-mcp-domain>/mcp"
    }
  }
}
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_HOST` | — | PostgreSQL host |
| `DB_PORT` | `5432` | PostgreSQL port |
| `DB_NAME` | — | Database name |
| `DB_USER` | — | Database user |
| `DB_PASSWORD` | — | Database password |
| `ALLOWED_SCHEMAS` | `public,marts,reporting` | Comma-separated schema allowlist |
| `MAX_ROWS` | `500` | Max rows returned per query |
| `QUERY_TIMEOUT` | `30` | Query timeout in seconds |
| `MART_DOCS_DIR` | `./knowledge` | Path to knowledge base folder |
| `MCP_TRANSPORT` | `streamable-http` | `stdio` for local, `streamable-http` for cloud |
| `MCP_HOST` | `0.0.0.0` | Bind host (cloud only) |
| `MCP_PORT` | `9000` | Bind port (cloud only) |

---

## DB User Setup (Least Privilege)

```sql
CREATE USER readonly_user WITH PASSWORD 'your_password';
GRANT CONNECT ON DATABASE analytics TO readonly_user;
GRANT USAGE ON SCHEMA marts, reporting, public TO readonly_user;
GRANT SELECT ON ALL TABLES IN SCHEMA marts TO readonly_user;
GRANT SELECT ON ALL TABLES IN SCHEMA reporting TO readonly_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA marts GRANT SELECT ON TABLES TO readonly_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA reporting GRANT SELECT ON TABLES TO readonly_user;
```

---

## Knowledge Base

Drop `.md` files into the `knowledge/` folder. Recommended structure:

```
knowledge/
├── metrics/          # Metric definitions + SQL
├── recipes/          # Common query patterns
├── business-context/ # Business rules, glossary, configs
└── architecture/     # Data model, table docs
```

Claude will use `list_knowledge_files` and `get_knowledge_file` to browse and read these before writing SQL.
