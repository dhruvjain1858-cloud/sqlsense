"""
Parser-based guardrail layer (added by Dhruv Jain, not upstream).

The original guardrails use regular expressions. Regexes see SQL as text, so
they miss dangerous queries that look harmless (SELECT ... INTO, dblink_exec,
SELECT u.* leaking a password column) and they wrongly block safe ones
(a ';' inside a string literal looks like a second statement).

This layer parses the query into a syntax tree with sqlglot and checks the
tree instead. It runs before the regex checks; both must pass.
"""

from __future__ import annotations

from typing import Optional

try:
    import sqlglot
    from sqlglot import exp
    HAVE_SQLGLOT = True
except ImportError:  # optional dependency
    HAVE_SQLGLOT = False

# sqlglot dialect names for the dialects SQLSense knows about.
_DIALECTS = {"postgres": "postgres", "mssql": "tsql", "snowflake": "snowflake", "standard": None}

# Functions that reach outside the query: other databases, files, server settings, locks.
_BLOCKED_FUNCTION_PREFIXES = (
    "dblink", "lo_", "pg_read", "pg_ls", "pg_stat_file", "pg_terminate", "pg_cancel",
    "pg_reload", "pg_rotate", "pg_advisory", "pg_sleep", "set_config", "pg_file",
    "query_to_xml", "xp_", "sp_",
)


def _write_node_types():
    names = ["Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter",
             "TruncateTable", "Command", "Copy", "Grant", "Set", "Transaction",
             "Commit", "Rollback"]
    return tuple(getattr(exp, n) for n in names if hasattr(exp, n))


def check_ast(sql: str, dialect: str = "standard",
              sensitive_columns: Optional[list[str]] = None,
              schema_columns: Optional[dict[str, list[str]]] = None,
              readonly: bool = True) -> Optional[tuple[str, str]]:
    """Return (reason, risk) if the query must be blocked, or None if it passes.
    risk is "high" for a plain write in read-only mode (same as the original
    regex layer) and "blocked" for everything that looks like an attack.

    sensitive_columns: column names that must never be returned.
    schema_columns: {table: [columns]}; used to stop SELECT * from leaking them.
    readonly: when False, write statements are left to the regex DML policy
        (allow_delete, allow_update, ...) and only the other checks run here.
    """
    try:
        statements = [s for s in sqlglot.parse(sql, read=_DIALECTS.get(dialect)) if s is not None]
    except sqlglot.errors.ParseError:
        return "Query could not be parsed, so it cannot be verified as safe.", "blocked"

    if len(statements) != 1:
        return "Exactly one statement is allowed (multi-statement injection guard).", "blocked"
    tree = statements[0]

    if readonly:
        # 1. Only read queries at the top level.
        set_ops = tuple(getattr(exp, n) for n in ("Union", "Intersect", "Except") if hasattr(exp, n))
        if not isinstance(tree, (exp.Select,) + set_ops):
            return f"Server is in readonly_mode. Only SELECT queries are allowed (got {type(tree).__name__.upper()}).", "high"

        # 2. No writes hidden anywhere inside, e.g. WITH x AS (DELETE ... RETURNING *) SELECT ...
        hidden = tree.find(*_write_node_types())
        if hidden is not None:
            return f"A {type(hidden).__name__.upper()} is hidden inside the query.", "blocked"

    for select in tree.find_all(exp.Select):
        # 3. SELECT ... INTO new_table creates a table.
        if select.args.get("into"):
            return "SELECT ... INTO creates a new table and is blocked.", "blocked"
        # 4. FOR UPDATE / FOR SHARE take row locks that can block other users.
        if select.args.get("locks"):
            return "Row-locking clauses (FOR UPDATE / FOR SHARE) are blocked.", "blocked"

    # 5. Functions that touch other databases, files or server settings.
    for fn in tree.find_all(exp.Func):
        name = (fn.name if isinstance(fn, exp.Anonymous) else fn.sql_name()).lower()
        if name.startswith(_BLOCKED_FUNCTION_PREFIXES):
            return f"Function '{name}' is blocked (reaches outside the query).", "blocked"

    # 6. SELECT * on a table that holds sensitive columns would return them.
    sensitive = {c.lower() for c in (sensitive_columns or [])}
    if sensitive and schema_columns and tree.find(exp.Star):
        cols_by_table = {t.lower(): {c.lower() for c in cols} for t, cols in schema_columns.items()}
        for table in tree.find_all(exp.Table):
            leaked = cols_by_table.get(table.name.lower(), set()) & sensitive
            if leaked:
                return (f"SELECT * on '{table.name}' would expose sensitive column(s) "
                        f"{sorted(leaked)}. List the columns you need explicitly."), "blocked"
    return None
