# How It All Works — Network Flow (Simple Guide)

---

## The Big Picture

Someone on the team opens Claude Desktop and asks:
> "What was yesterday's revenue?"

Here is every hop that happens between that question and the answer.

---

## Step-by-Step Flow

```
[1] Team Member's Laptop
        │
        │  Types question into Claude Desktop
        ▼
[2] Claude (the AI)
        │
        │  Thinks: "I need to query the database"
        │  Calls the tool: execute_query("SELECT ...")
        ▼
[3] Claude Desktop (on the laptop)
        │
        │  Makes an HTTPS request to the MCP server
        │  POST https://your-mcp-domain.com/mcp
        ▼
[4] Cloudflare DNS
        │
        │  "your-mcp-domain.com? That's YOUR.EC2.IP"
        │  (Grey cloud = just points the way, steps aside)
        ▼
[5] AWS EC2 Server (YOUR.EC2.IP)
        │
        │  Request arrives at the server
        ▼
[6] Nginx (on the EC2)
        │
        │  "your-mcp-domain.com request, I'll handle SSL
        │   and forward this to the Python app on port 9000"
        │  proxy_pass → http://localhost:9000/mcp
        ▼
[7] Python MCP Server (port 9000)
        │
        │  Receives the tool call from Claude
        │  Validates: is this a SELECT query? ✅
        │  Runs the SQL against the database
        ▼
[8] PostgreSQL Database
        │
        │  Executes the query
        │  Returns rows of data
        ▼
[7] Python MCP Server
        │
        │  Packages results as JSON
        │  Sends back to Claude Desktop
        ▼
[3] Claude Desktop
        │
        │  Returns the JSON to Claude (the AI)
        ▼
[2] Claude (the AI)
        │
        │  Reads the numbers, formats a human answer
        ▼
[1] Team Member sees:
    "Yesterday's revenue was $124,500 across 3 channels."
```

---

## What Each Layer Does

| Layer | What it does | Where it lives |
|-------|-------------|----------------|
| Claude Desktop | The chat app. Sends tool calls to MCP server | Team member's laptop |
| Cloudflare DNS | Translates domain name → IP address. Steps aside (grey cloud) | Cloudflare's servers |
| AWS EC2 | The cloud server where everything runs | AWS Tokyo region |
| Nginx | Web server. Handles HTTPS/SSL and forwards to Python | On the EC2 |
| Python MCP Server | Runs the actual SQL. Holds DB credentials | On the EC2, port 9000 |
| PostgreSQL | The database with all the data | Your DB server |

---

## Why Cloudflare Had to Be "Grey Cloud"

Cloudflare normally sits in the middle and inspects traffic. That's fine for websites.

But our MCP server uses a **persistent connection** — it stays open the whole session. Cloudflare sees an open connection with no end and kills it with a 503 error.

Grey cloud = Cloudflare only answers "what's the IP?" and gets out of the way. Traffic goes directly to the EC2.

```
ORANGE CLOUD (broken for MCP):        GREY CLOUD (working):

Laptop → Cloudflare → EC2            Laptop → EC2
         (intercepts,                          (direct,
          kills connection)                     no middleman)
```

---

## Why Nginx Is Needed

The Python MCP server runs on port 9000. But:
- Port 9000 is not publicly accessible (blocked by the network)
- There's no SSL on port 9000

Nginx sits on ports 80/443 (the standard web ports), handles the SSL certificate, and forwards the request internally to port 9000 — which only accepts connections from inside the same server.

```
Internet                  Inside EC2
─────────                 ──────────
HTTPS :443  →  Nginx  →  Python :9000
                ↑
         Handles SSL,
         forwards internally
```

---

## Why Claude Doesn't Know the DB Password

The credentials are only in the `.env` file on the EC2. Claude Desktop never sees them. Claude the AI never sees them.

```
Claude (the AI)   →   only sees: query results (JSON)
Claude Desktop    →   only knows: the MCP server URL
Python MCP server →   holds the DB credentials, runs the SQL
PostgreSQL        →   only accepts connections from MCP server
```

---

## The One Fix Still Needed

Nginx is currently forwarding requests to `localhost:9000` (root).
The Python MCP server's endpoint is at `localhost:9000/mcp`.

Change in `/etc/nginx/sites-available/your-mcp-domain.com`:
```
BEFORE: proxy_pass http://127.0.0.1:9000;
AFTER:  proxy_pass http://127.0.0.1:9000/mcp;
```

Then reload Nginx:
```bash
sudo nginx -s reload
```

That's the last step.

---

## Summary of Issues We Hit and How They Were Solved

| Issue | Cause | Fix |
|-------|-------|-----|
| `No such file or directory` | Claude Desktop couldn't find `python` | Used full path to venv Python |
| `mart_docs://` URI error | Underscore not allowed in URI scheme | Changed to `mart-docs://` |
| Shell script blocked | macOS sandbox blocked scripts on Desktop | Loaded `.env` inside `server.py` |
| 503 on port 9000 | Cloudflare proxy intercepting SSE | Switched to grey cloud DNS |
| "Not valid MCP config" | Remote MCPs managed via UI, not config file | Added via Claude Desktop UI by org admin |
| Posts going to wrong path | Nginx proxying to root instead of `/mcp` | Change `proxy_pass` to include `/mcp` |
