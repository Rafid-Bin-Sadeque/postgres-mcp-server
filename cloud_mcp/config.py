import os

DB_HOST     = os.environ.get("DB_HOST", "localhost")
DB_PORT     = int(os.environ.get("DB_PORT", "5432"))
DB_NAME     = os.environ.get("DB_NAME", "analytics")
DB_USER     = os.environ.get("DB_USER", "readonly_user")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

# Hard cap on rows returned per query — protects Claude's context window
MAX_ROWS = int(os.environ.get("MAX_ROWS", "500"))

# Query execution timeout in seconds
QUERY_TIMEOUT = int(os.environ.get("QUERY_TIMEOUT", "30"))

# Schemas the chatbot is allowed to query
ALLOWED_SCHEMAS = set(
    os.environ.get("ALLOWED_SCHEMAS", "public,marts,reporting").split(",")
)

# Path to mart documentation markdown files (fed as MCP resources)
MART_DOCS_DIR = os.environ.get("MART_DOCS_DIR", "./mart_docs")
