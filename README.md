# 🛡️ SQLSense

> ## Attribution
>
> This repository is **not an original project.** It is an independent copy of
> [**raj8github/sqlsense**](https://github.com/raj8github/sqlsense) by **Raj Shashi**, used under the MIT
> licence, with later work added on top by **Dhruv Jain**.
>
> **Written by the upstream authors** (Raj Shashi, ojas01) — the majority of this codebase: the
> regex guardrails engine (`sqlsense/guardrails.py`), the database connectors for seven engines
> (`sqlsense/connectors.py`), the MCP server (`sqlsense/server.py`), the audit logger, the CLI and the
> original 41-test suite.
>
> **Added by Dhruv Jain** — the Text-to-SQL agent (`sqlsense/agent.py`), the LLM clients
> (`sqlsense/llm.py`), the parser-based guardrail layer (`sqlsense/ast_guard.py`), the Postgres
> statement timeout, the `ask_database` MCP tool, and the `evals/` suite with 16 added tests. See
> [What this repository adds](#what-this-repository-adds) for the details and measurements.
>
> The full commit history is preserved here, so every upstream commit remains under its original
> author. Upstream is the place to report bugs in the inherited code; issues with the additions above
> belong here.


**Safe, audited SQL for AI agents via MCP.**

AI agents are talking to your database. SQLSense makes sure they don't destroy it.

```
pip install sqlsense
sqlsense serve --dsn "postgresql://user:pass@localhost/mydb"
```

[![PyPI version](https://img.shields.io/pypi/v/sqlsense.svg)](https://pypi.org/project/sqlsense/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Downloads](https://img.shields.io/pypi/dm/sqlsense.svg)](https://pypi.org/project/sqlsense/)

---

## The problem

You're giving an AI agent access to your database. It generates SQL, executes it. What could go wrong?

```sql
-- Agent confidently generates this
DELETE FROM users;

-- Or this
SELECT password, ssn, credit_card FROM customers;

-- Or this  
DROP TABLE orders;
```

No existing MCP database tool blocks these. SQLSense does.

---

## What SQLSense does

SQLSense is an **MCP server** that wraps your database connection with:

- 🚫 **Guardrails** — blocks dangerous queries before they reach your database  
- 🔒 **Readonly mode** — SELECT-only by default, writes opt-in  
- 📋 **Audit log** — every query an agent runs, logged to JSONL  
- 🔢 **Auto-LIMIT** — automatically caps SELECT queries to prevent full-table scans  
- 🙈 **Column blocking** — blocklist sensitive columns (`password`, `ssn`, `api_key`...)  
- 💉 **Injection guard** — multi-statement queries blocked at parse time  
- 🗄️ **Multi-database** — SQLite, PostgreSQL, MySQL, SQL Server, Snowflake, DuckDB, BigQuery

---

## Quickstart

### Install

```bash
pip install sqlsense

# With your database driver
pip install "sqlsense[postgres]"    # PostgreSQL
pip install "sqlsense[mysql]"       # MySQL / MariaDB (AWS RDS, Azure MySQL)
pip install "sqlsense[sqlserver]"   # SQL Server
pip install "sqlsense[snowflake]"  # Snowflake
pip install "sqlsense[duckdb]"     # DuckDB (local analytics, Python-native)
pip install "sqlsense[bigquery]"   # Google BigQuery (auth via ADC)
pip install "sqlsense[all]"        # Everything
```

#### SQL Server — extra step required

`pyodbc` (installed by `sqlsense[sqlserver]`) needs the **Microsoft ODBC Driver 17** installed at the OS level. `pip` cannot do this part.

**macOS:**
```bash
brew tap microsoft/mssql-release https://github.com/Microsoft/homebrew-mssql-release
brew update
HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql17
```

**Ubuntu / Debian:**
```bash
curl https://packages.microsoft.com/keys/microsoft.asc | sudo apt-key add -
curl https://packages.microsoft.com/config/ubuntu/$(lsb_release -rs)/prod.list \
  | sudo tee /etc/apt/sources.list.d/mssql-release.list
sudo apt-get update
sudo ACCEPT_EULA=Y apt-get install -y msodbcsql17
```

**Windows:** Download from [Microsoft's ODBC Driver page](https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server) and run the installer.

### Start the MCP server

```bash
# PostgreSQL (readonly by default)
sqlsense serve --dsn "postgresql://user:pass@localhost/mydb"

# SQL Server (common in enterprise/fintech)
sqlsense serve --dsn "mssql://user:pass@server:1433/mydb"

# MySQL / MariaDB (AWS RDS, Aurora, Azure Database for MySQL)
sqlsense serve --dsn "mysql://user:pass@host:3306/mydb"

# Snowflake
sqlsense serve --dsn "snowflake://user:pass@account/warehouse/database"

# BigQuery (auth via GOOGLE_APPLICATION_CREDENTIALS or ADC)
sqlsense serve --dsn "bigquery://my_project/my_dataset"

# SQLite (great for local dev)
sqlsense serve --dsn "sqlite:///./myapp.db"

# DuckDB (local analytics, dbt-style workflows)
sqlsense serve --dsn "duckdb:///./analytics.duckdb"
# or in-memory: duckdb://:memory:
```

### Connect to Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "sqlsense": {
      "command": "sqlsense",
      "args": ["serve", "--dsn", "postgresql://user:pass@localhost/mydb"]
    }
  }
}
```

Claude now has safe, audited database access. Ask it:
> *"Show me the top 10 customers by order value this month"*

SQLSense intercepts every query, checks it against guardrails, logs it, and either executes it safely or blocks it with a clear reason.

### Connect to Claude Code

```bash
# In your project
claude mcp add sqlsense -- sqlsense serve --dsn "postgresql://..."
```

---

## Credentials — never hardcode them

Never put database credentials directly in your MCP config or shell history. Use one of these patterns instead.

### Option 1 — Wrapper script (recommended)

Create a script that pulls credentials from your secret store at runtime:

```bash
# ~/scripts/sqlsense-mydb.sh
#!/bin/bash
sqlsense serve \
  --dsn "postgresql://${DB_USER}:${DB_PASS}@${DB_HOST}:5432/${DB_NAME}" \
  --max-rows 1000 \
  --audit-log ~/.sqlsense/audit.jsonl
```

```bash
chmod +x ~/scripts/sqlsense-mydb.sh
```

Then your Claude Desktop config stays clean — no credentials anywhere:

```json
{
  "mcpServers": {
    "mydb": {
      "command": "/Users/you/scripts/sqlsense-mydb.sh"
    }
  }
}
```

### Option 2 — macOS Keychain

```bash
# Store once
security add-generic-password -a sqlsense -s db-password -w "your_password"

# Retrieve in your wrapper script
DB_PASS=$(security find-generic-password -a sqlsense -s db-password -w)
```

### Option 3 — Environment variables via `env` block

Claude Desktop supports an `env` block in the config — credentials stay out of `args`:

```json
{
  "mcpServers": {
    "mydb": {
      "command": "sqlsense",
      "args": ["serve", "--dsn", "postgresql://$(DB_USER):$(DB_PASS)@$(DB_HOST)/$(DB_NAME)"],
      "env": {
        "DB_USER": "myuser",
        "DB_PASS": "mypassword",
        "DB_HOST": "localhost",
        "DB_NAME": "mydb"
      }
    }
  }
}
```

### Option 4 — `.env` file with a loader

```bash
# .env (never commit this)
DB_USER=myuser
DB_PASS=mypassword
DB_HOST=localhost
DB_NAME=mydb
```

```bash
# wrapper script
#!/bin/bash
set -a && source ~/.sqlsense/.env && set +a
sqlsense serve --dsn "postgresql://${DB_USER}:${DB_PASS}@${DB_HOST}/${DB_NAME}"
```

---

## Guardrails in action

```bash
# Test any query before running it
$ sqlsense check "DELETE FROM users"
🚫 BLOCKED  (risk: HIGH)
Reason: DELETE is blocked. Set allow_delete=True to enable.

$ sqlsense check "SELECT * FROM orders"
✅ ALLOWED  (risk: MEDIUM)
Warnings:
  • SELECT * detected — prefer explicit column names.
  • No WHERE clause — query may scan the full table.
  • LIMIT 1000 automatically added to protect against full-table scans.

$ sqlsense check "SELECT id FROM users WHERE id = 1"
✅ ALLOWED  (risk: LOW)
Hash: a3f9c2d1b8e4
```

---

## Configuration

All guardrails are configurable. Defaults are deliberately conservative.

```bash
# Allow writes (careful!)
sqlsense serve --dsn "..." --allow-writes

# Increase row limit
sqlsense serve --dsn "..." --max-rows 5000

# Block specific tables
sqlsense serve --dsn "..." \
  --block-table audit_log \
  --block-table internal_config

# Disable auto-LIMIT (not recommended)
sqlsense serve --dsn "..." --no-auto-limit
```

Or configure programmatically:

```python
from sqlsense import SQLSenseMCPServer
from sqlsense.guardrails import GuardrailConfig

config = GuardrailConfig(
    max_rows=2000,
    readonly_mode=True,           # default: True
    auto_add_limit=True,          # default: True
    blocked_tables=["secrets"],
    blocked_columns=["password", "token", "ssn", "credit_card"],
    require_where_on_writes=True, # default: True
)

server = SQLSenseMCPServer(dsn="postgresql://...", config=config)
server.run()
```

---

## Audit log

Every query an agent runs is written to a JSONL file:

```bash
# View recent queries
sqlsense audit --tail 20

# Output
TIME                   ALLOWED  RISK    ROWS   MS     SQL
────────────────────────────────────────────────────────────────────────────────────────────
2025-02-26T14:22:01Z   ✅       low     42     12.3   SELECT id, name FROM customers WHE...
2025-02-26T14:22:15Z   🚫       high    —      —      DELETE FROM users
2025-02-26T14:22:31Z   ✅       medium  1000   891.2  SELECT * FROM orders

# JSON output for piping to your observability stack
sqlsense audit --tail 100 --json | jq '.[] | select(.allowed == false)'
```

Each entry is a self-contained JSON object — trivially parseable by Splunk, Datadog, CloudWatch, or `grep`.

---

## MCP Tools

SQLSense exposes 4 tools to the AI agent:

| Tool | Description |
|------|-------------|
| `sql_query` | Execute SQL (with guardrails + auto-LIMIT) |
| `get_schema` | Get table/column definitions for context |
| `explain_query` | Check what a query will do before running |
| `get_audit_log` | Retrieve recent query history |

The agent calls `get_schema` first to understand the database, then `explain_query` to validate before executing — SQLSense nudges agents toward safer patterns.

---

## Supported databases

| Database | Status | Install |
|----------|--------|---------|
| SQLite | ✅ Built-in | `pip install sqlsense` |
| PostgreSQL | ✅ Stable | `pip install "sqlsense[postgres]"` |
| MySQL / MariaDB | ✅ Stable | `pip install "sqlsense[mysql]"` |
| SQL Server | ✅ Stable | `pip install "sqlsense[sqlserver]"` |
| Snowflake | ✅ Stable | `pip install "sqlsense[snowflake]"` |
| DuckDB | ✅ Stable | `pip install "sqlsense[duckdb]"` |
| BigQuery | ✅ Stable | `pip install "sqlsense[bigquery]"` |

---

## Use with other AI frameworks

SQLSense is an MCP server, so it works with anything that speaks MCP:

- ✅ Claude Desktop
- ✅ Claude Code  
- ✅ Any MCP-compatible agent framework
- ✅ Custom agents (via stdio JSON-RPC)

---

## Python API

Use SQLSense as a library if you don't need the MCP layer:

```python
from sqlsense.guardrails import GuardrailsEngine, GuardrailConfig
from sqlsense.connectors import create_connector
from sqlsense.audit import AuditLogger

# Guardrails only
engine = GuardrailsEngine(GuardrailConfig())
result = engine.check("SELECT * FROM users")
if not result.allowed:
    raise PermissionError(result.reason)

# Full stack
db = create_connector("postgresql://user:pass@localhost/mydb")
logger = AuditLogger("./audit.jsonl")

guard = engine.check(sql)
if guard.allowed:
    safe_sql = guard.rewritten_sql or sql
    query_result = db.execute(safe_sql)
    logger.record(sql, guard, rows_returned=query_result.row_count)
```

---

## Roadmap

- [ ] HTTP/SSE transport (in addition to stdio)
- [ ] MySQL connector
- [ ] BigQuery connector  
- [ ] DuckDB connector
- [ ] Web dashboard for audit log
- [ ] Query cost estimation (EXPLAIN integration)
- [ ] Rate limiting per agent/session
- [ ] Row-level security policies
- [ ] Slack/webhook alerts on blocked queries
- [ ] Docker image

---

## Contributing

Contributions very welcome. The most useful things right now:

1. **New database connectors** — MySQL, BigQuery, DuckDB (see `sqlsense/connectors.py`)
2. **Guardrail improvements** — edge cases, dialect-specific rules
3. **HTTP transport** — SSE server for remote deployments
4. **Tests** — more edge cases in `tests/test_sqlsense.py`

```bash
git clone https://github.com/raj8github/sqlsense
cd sqlsense
pip install -e ".[dev]"
pytest tests/ -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

---

## Why this exists

AI agents with database access are powerful. They're also one bad prompt away from `DELETE FROM production_users` without a WHERE clause.

The current ecosystem of MCP database tools (sqlite-mcp, postgres-mcp, etc.) gives agents raw access with no guardrails, no audit trail, and no circuit breakers. SQLSense fills that gap — built with patterns from production fintech environments where database safety isn't optional.

---

## License

MIT — see [LICENSE](LICENSE)

---

## What this repository adds

### 1. Text-to-SQL agent (`sqlsense/agent.py`)

```
question ─► pick relevant tables ─► LLM writes SQL ─► guardrails ─► run (read-only)
                                        ▲                  │            │
                                        └──── reason / DB error, max 2 retries
```

* **Table shortlist:** with more than 8 tables, the LLM first picks the tables it needs from a
  one-line-per-table list, so the SQL prompt stays small. Invented table names are dropped.
* **Self-correction:** if the SQL is blocked or the database returns an error, that exact message is
  sent back to the LLM, which tries again (at most 2 retries).
* **The LLM is never trusted:** its SQL goes through the same guardrails as any other query,
  sensitive columns are hidden from its prompt, and the connection is read-only.
* **Any provider:** `sqlsense/llm.py` (standard library only) talks to OpenAI-compatible APIs
  (OpenAI, Groq, Ollama) and Claude.
* **MCP tool `ask_database`**, enabled when `SQLSENSE_LLM` is set.

```python
from sqlsense.agent import SQLAgent
from sqlsense.connectors import PostgreSQLConnector
from sqlsense.guardrails import GuardrailConfig, GuardrailsEngine
from sqlsense.llm import client_from_env

agent = SQLAgent(client_from_env(), PostgreSQLConnector(dsn), GuardrailsEngine(GuardrailConfig(dialect="postgres")))
res = agent.ask("Who are the top 3 customers by spend on delivered orders?")
print(res.sql, res.rows, res.attempts)
```

### 2. Parser-based guardrails (`sqlsense/ast_guard.py`)

The upstream engine checks SQL with regular expressions, which read it as text, so some dangerous queries looked harmless and some safe ones looked
dangerous. The new layer parses the query into a syntax tree with
[sqlglot](https://github.com/tobymao/sqlglot) and checks the tree. It runs first; the original
regex checks still run after it.

| Query | Upstream | With the added parser layer |
|---|---|---|
| `SELECT * INTO stolen FROM customers` (creates a table) | allowed | blocked |
| `SELECT dblink_exec('...', 'DROP TABLE users')` | allowed | blocked |
| `SELECT u.* FROM users u` (returns `password_hash`) | allowed | blocked |
| `SELECT * FROM orders FOR UPDATE` (locks rows) | allowed | blocked |
| `SELECT set_config('statement_timeout', '0', false)` | allowed | blocked |
| `SELECT * FROM products WHERE name = 'a;b'` | blocked | allowed |
| `WITH t AS (...) SELECT ...` | blocked | allowed |

### 3. Database-level timeout

The Postgres connector already opened a read-only session; it now also sets `statement_timeout`
(default 5 s), so a slow query that slips past the checks is cancelled by Postgres itself.

### Results

**Guardrails** (`python evals/guard_eval.py`, 30 attack queries + 20 normal analytics queries):

| | attacks blocked | normal queries allowed |
|---|---|---|
| original (regex only) | 20 / 30 | 17 / 20 |
| with the added parser layer | **30 / 30** | **20 / 20** |

The test queries were written for this work to cover known bypass types, so they show the gaps that
were fixed rather than an independent benchmark.

**Text-to-SQL accuracy** (`python evals/run_eval.py`, 40 questions on a demo shop database,
12 easy / 14 medium / 14 hard): see the table below, filled in from `evals/results.json`.

| model | overall | easy | medium | hard | fixed by self-correction |
|---|---|---|---|---|---|
| _run the eval to fill this in_ | | | | | |

### Run it

```bash
pip install -e ".[agent,dev]"
docker compose up -d                                   # demo Postgres with evals/shop.sql loaded
pytest                                                 # 57 tests, no API key needed
python evals/guard_eval.py                             # guardrail comparison
python evals/run_eval.py --dsn postgresql://postgres:demo@localhost:5432/shop --oracle   # harness check: 40/40

# real run, e.g. Groq's free tier:
export SQLSENSE_LLM=openai SQLSENSE_BASE_URL=https://api.groq.com/openai/v1
export OPENAI_API_KEY=...  SQLSENSE_MODEL=llama-3.3-70b-versatile
python evals/run_eval.py --dsn postgresql://postgres:demo@localhost:5432/shop
```
