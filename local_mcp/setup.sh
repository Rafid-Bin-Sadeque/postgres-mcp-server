#!/usr/bin/env bash
# One-time setup script for the PostgreSQL MCP server

set -e

echo "==> Creating virtual environment..."
python3 -m venv .venv

echo "==> Activating venv and installing dependencies..."
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "==> Copying .env.example -> .env (fill in your real values)"
cp -n .env.example .env || echo ".env already exists, skipping."

echo ""
echo "Done. Next steps:"
echo "  1. Edit .env with your real DB credentials"
echo "  2. Drop your mart .md files into mart_docs/"
echo "  3. Register the MCP server in Claude Desktop:"
echo "     cp claude_mcp_config.json ~/Library/Application\ Support/Claude/claude_desktop_config.json"
echo "  4. Or for Claude Code CLI, add to .claude/settings.json under 'mcpServers'"
echo ""
echo "Test the server locally:"
echo "  source .venv/bin/activate && python server.py"
