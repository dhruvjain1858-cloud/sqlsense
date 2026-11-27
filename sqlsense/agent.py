"""
Text-to-SQL agent (added by Dhruv Jain, not upstream).

    question --> pick relevant tables --> LLM writes SQL --> guardrails --> run
                                              ^                  |          |
                                              +--- error/reason -+----------+
                                                   (self-correction, max 2 retries)

The LLM is never trusted: every query it writes goes through the same
guardrails as any other query, and the database connection is read-only.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional

from .connectors import BaseConnector
from .guardrails import GuardrailsEngine

# Below this many tables we send the whole schema; above it we ask the LLM
# to shortlist tables first so the prompt stays small and focused.
TABLE_LOOKUP_THRESHOLD = 8

SQL_SYSTEM = """You translate questions into one read-only {dialect} SQL query.
Rules:
- Use only the tables and columns listed in the schema. Never invent names.
- A single SELECT (WITH ... SELECT is fine). No writes, no SELECT *, no comments.
- Reply with JSON only: {{"sql": "...", "explanation": "one short sentence"}}"""

TABLE_SYSTEM = """Pick the tables needed to answer the question.
Reply with JSON only: {"tables": ["name", ...]}"""


@dataclass
class AgentResult:
    ok: bool
    question: str
    sql: Optional[str] = None
    explanation: str = ""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    attempts: int = 0
    tables: list = field(default_factory=list)
    error: Optional[str] = None
    trace: list = field(default_factory=list)  # one entry per attempt, for debugging and the README demo


def _parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in ```json fences or add a sentence; take the first {...}."""
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("reply contained no JSON object")
    return json.loads(match.group(0))


class SQLAgent:
    def __init__(self, llm, db: BaseConnector, guardrails: GuardrailsEngine, *,
                 max_retries: int = 2, audit=None):
        self.llm, self.db, self.guardrails = llm, db, guardrails
        self.max_retries = max_retries
        self.audit = audit
        self._schema: Optional[dict] = None

    # ---- public ------------------------------------------------------------

    def ask(self, question: str) -> AgentResult:
        schema = self._get_schema()
        tables = self._pick_tables(question, schema)
        schema_text = self._schema_text({t: schema[t] for t in tables})
        result = AgentResult(ok=False, question=question, tables=tables)
        feedback = ""

        for attempt in range(1, self.max_retries + 2):
            result.attempts = attempt
            prompt = f"Schema:\n{schema_text}\n\nQuestion: {question}"
            if feedback:
                prompt += f"\n\nYour previous attempt failed. Fix it.\n{feedback}"

            try:
                reply = _parse_json(self.llm.complete(
                    SQL_SYSTEM.format(dialect=self.guardrails.config.dialect), prompt))
                sql = str(reply["sql"]).strip().rstrip(";")
            except (ValueError, KeyError, TypeError) as e:
                feedback = f"Your reply was not valid JSON with an 'sql' key ({e})."
                result.trace.append({"attempt": attempt, "error": feedback})
                continue

            guard = self.guardrails.check(sql)
            if not guard.allowed:
                feedback = f"SQL:\n{sql}\nIt was blocked by the safety layer: {guard.reason}"
                result.trace.append({"attempt": attempt, "sql": sql, "blocked": guard.reason})
                if self.audit:
                    self.audit.record(sql, guard)
                continue

            try:
                out = self.db.execute(guard.rewritten_sql or sql)
            except Exception as e:  # the database's own error message is the best hint
                feedback = f"SQL:\n{sql}\nThe database returned an error: {str(e).strip()[:300]}"
                result.trace.append({"attempt": attempt, "sql": sql, "db_error": str(e)[:300]})
                self._rollback()
                continue

            if self.audit:
                self.audit.record(sql, guard, rows_returned=out.row_count, duration_ms=out.duration_ms)
            result.trace.append({"attempt": attempt, "sql": sql, "rows": out.row_count})
            result.ok, result.sql = True, sql
            result.explanation = str(reply.get("explanation", ""))
            result.columns, result.rows = out.columns, out.rows
            return result

        result.error = f"Gave up after {result.attempts} attempts. Last problem: {feedback}"
        return result

    # ---- steps -------------------------------------------------------------

    def _get_schema(self) -> dict:
        if self._schema is None:
            self._schema = self.db.get_schema()
            # Let the parser guardrail know which tables hold sensitive columns.
            self.guardrails.config.schema_columns = {
                t: [c["name"] for c in cols] for t, cols in self._schema.items()}
        return self._schema

    def _pick_tables(self, question: str, schema: dict) -> list:
        if len(schema) <= TABLE_LOOKUP_THRESHOLD:
            return sorted(schema)
        # Compact list: one line per table with its column names.
        listing = "\n".join(f"- {t}: {', '.join(c['name'] for c in cols)}" for t, cols in sorted(schema.items()))
        try:
            picked = _parse_json(self.llm.complete(TABLE_SYSTEM, f"Tables:\n{listing}\n\nQuestion: {question}"))
            tables = [t for t in picked.get("tables", []) if t in schema]
        except (ValueError, AttributeError):
            tables = []
        return sorted(tables) or sorted(schema)  # if the shortlist fails, fall back to everything

    def _schema_text(self, schema: dict) -> str:
        blocked = {c.lower() for c in self.guardrails.config.blocked_columns}
        lines = []
        for table, cols in schema.items():
            # Don't even show the model the sensitive columns.
            visible = [f"{c['name']} {c['type']}" for c in cols if c["name"].lower() not in blocked]
            lines.append(f"{table}({', '.join(visible)})")
        return "\n".join(lines)

    def _rollback(self):
        conn = getattr(self.db, "_conn", None)
        if conn is not None and not getattr(conn, "autocommit", True):
            try:
                conn.rollback()
            except Exception:
                pass
