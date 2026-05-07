# Setup Instructions — PostgreSQL MCP Server

Step-by-step guide to get the chatbot talking to your Postgres database via Claude.

---

## Before you start — what you need
- Python 3.11+
- Access to your PostgreSQL database
- A read-only Postgres user (or ability to create one)
- Claude Desktop app OR Claude Code CLI installed

---

## Step 1 — Create a read-only database user

Run this in your Postgres database (as an admin user):

```sql
-- Create the user
CREATE USER readonly_user WITH PASSWORD 'choose_a_strong_password';

-- Allow it to connect
GRANT CONNECT ON DATABASE your_db_name TO readonly_user;

-- Allow it to see the schemas
GRANT USAGE ON SCHEMA public TO readonly_user;
GRANT USAGE ON SCHEMA marts TO readonly_user;
GRANT USAGE ON SCHEMA reporting TO readonly_user;

-- Allow SELECT on all existing tables
GRANT SELECT ON ALL TABLES IN SCHEMA marts TO readonly_user;
GRANT SELECT ON ALL TABLES IN SCHEMA reporting TO readonly_user;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO readonly_user;

-- Allow SELECT on future tables too
ALTER DEFAULT PRIVILEGES IN SCHEMA marts GRANT SELECT ON TABLES TO readonly_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA reporting GRANT SELECT ON TABLES TO readonly_user;
```

> Replace `your_db_name`, `marts`, `reporting` with your actual DB name and schema names.

---

## Step 2 — Install the MCP server

Open a terminal, navigate to this folder, and run:

```bash
cd /Users/<your-username>/Desktop/mcp_server

# Run the setup script (creates venv + installs deps)
./setup.sh
```

If you get a permission error on setup.sh:
```bash
chmod +x setup.sh && ./setup.sh
```

---

## Step 3 — Fill in your credentials

```bash
cp .env.example .env
```

Open `.env` and fill in your real values:

```
DB_HOST=your-postgres-host.example.com
DB_PORT=5432
DB_NAME=your_db_name
DB_USER=readonly_user
DB_PASSWORD=the_password_you_set_in_step_1
ALLOWED_SCHEMAS=public,marts,reporting
MAX_ROWS=500
QUERY_TIMEOUT=30
MART_DOCS_DIR=./mart_docs
```

> Never commit `.env` to git. It is already in `.gitignore`.

---

## Step 4 — Add your mart documentation files

Drop your existing mart `.md` files into the `mart_docs/` folder:

```bash
cp /path/to/your/mart_docs/*.md ./mart_docs/
```

Claude will read these files to understand your data model before writing SQL.
Each file should describe the table, columns, and example queries.

---

## Step 5 — Test the server locally

```bash
source .venv/bin/activate
python server.py
```

You should see the server start with no errors. Press `Ctrl+C` to stop it.

---

## Step 6 — Register with Claude

### Option A: Claude Desktop app

1. Open (or create) the config file:
   ```
   ~/Library/Application Support/Claude/claude_desktop_config.json
   ```

2. Paste in the contents of `claude_mcp_config.json` from this folder.
   If the file already has other MCP servers, just add the `"postgres-analytics"` block inside the existing `"mcpServers"` object.

3. Update the `env` block with your actual credentials (same values as your `.env`).

4. Restart Claude Desktop.

### Option B: Claude Code CLI

Add the block from `claude_mcp_config.json` to your `.claude/settings.json` under `"mcpServers"`.

---

## Step 7 — Verify it works in Claude

Open Claude and try these prompts:

```
List the available schemas in the database.
```
```
What tables are in the marts schema?
```
```
Describe the columns in the fct_daily_revenue table.
```
```
What was yesterday's total net revenue?
```

Claude should call the MCP tools automatically and return real data.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `connection refused` | Check DB_HOST, DB_PORT, and that Postgres accepts remote connections |
| `permission denied` | Make sure the readonly_user has GRANT SELECT on the schemas |
| `schema not allowed` | Add the schema name to ALLOWED_SCHEMAS in .env |
| MCP server not showing in Claude | Restart Claude Desktop after editing the config file |
| Query returns too few rows | Increase MAX_ROWS in .env (keep under 1000 for Claude context) |
| Query times out | Increase QUERY_TIMEOUT in .env or optimise the query |

---

## How it works (for your understanding)

```
You ask Claude a question
    │
    ▼
Claude thinks and decides to call a tool
    │  (e.g. execute_query with a SELECT statement)
    ▼
MCP server (server.py) receives the tool call
    │  validates it is a SELECT, checks schema allowlist
    ▼
psycopg2 runs the query against Postgres
    │  (using the read-only credentials from .env)
    ▼
Results returned as JSON to Claude
    │
    ▼
Claude formats a human-readable answer for you
```

**Claude never has the DB credentials.** Only the MCP server does.

---

## Adding new mart docs later

Just drop a new `.md` file into `mart_docs/` — no restart needed.
Claude will pick it up on the next conversation.
