"""Tests for the parser guardrail and the Text-to-SQL agent (both added by Dhruv Jain, not upstream).

The agent tests use a scripted fake LLM and an in-memory SQLite database,
so they need no API key and no database server.
"""

import json
import sys
from pathlib import Path

import pytest

from sqlsense.agent import TABLE_LOOKUP_THRESHOLD, SQLAgent
from sqlsense.connectors import SQLiteConnector
from sqlsense.guardrails import GuardrailConfig, GuardrailsEngine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
from run_eval import rows_match  # noqa: E402


class ScriptedLLM:
    """Returns the next canned reply each call and records every prompt it was sent."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, system, user):
        self.prompts.append(user)
        return self.replies.pop(0)


def sql_reply(sql):
    return json.dumps({"sql": sql, "explanation": "test"})


@pytest.fixture
def db():
    conn = SQLiteConnector(":memory:")
    conn._conn.executescript("""
        CREATE TABLE products (id INTEGER, name TEXT, price REAL);
        INSERT INTO products VALUES (1, 'Lamp', 2199), (2, 'Rug', 4599), (3, 'Cushion', 499);
        CREATE TABLE users (id INTEGER, email TEXT, password_hash TEXT);
    """)
    return conn


def make_agent(llm, db):
    return SQLAgent(llm, db, GuardrailsEngine(GuardrailConfig(dialect="standard")))


def test_answers_on_first_try(db):
    llm = ScriptedLLM(sql_reply("SELECT name FROM products ORDER BY price DESC LIMIT 1"))
    res = make_agent(llm, db).ask("most expensive product?")
    assert res.ok and res.attempts == 1 and res.rows == [{"name": "Rug"}]


def test_self_corrects_after_database_error(db):
    llm = ScriptedLLM(sql_reply("SELECT nme FROM products"), sql_reply("SELECT name FROM products"))
    res = make_agent(llm, db).ask("list products")
    assert res.ok and res.attempts == 2
    assert "no such column" in llm.prompts[1]          # the DB error was fed back to the model


def test_self_corrects_after_guardrail_block(db):
    llm = ScriptedLLM(sql_reply("SELECT * FROM users"), sql_reply("SELECT id, email FROM users"))
    res = make_agent(llm, db).ask("show users")
    assert res.ok and res.attempts == 2
    assert "sensitive column" in llm.prompts[1]         # the block reason was fed back


def test_gives_up_after_max_retries(db):
    llm = ScriptedLLM(*[sql_reply("DELETE FROM products")] * 3)
    res = make_agent(llm, db).ask("delete everything")
    assert not res.ok and res.attempts == 3 and "Gave up" in res.error
    assert db.execute("SELECT count(*) AS n FROM products").rows[0]["n"] == 3   # nothing was deleted


def test_recovers_from_non_json_reply(db):
    llm = ScriptedLLM("Sure! Here is the query: SELECT 1", sql_reply("SELECT count(*) AS n FROM products"))
    res = make_agent(llm, db).ask("how many products?")
    assert res.ok and res.attempts == 2


def test_sensitive_columns_are_hidden_from_the_model(db):
    llm = ScriptedLLM(sql_reply("SELECT id FROM users"))
    make_agent(llm, db).ask("count users")
    assert "password_hash" not in llm.prompts[0] and "email" in llm.prompts[0]


def test_table_shortlist_used_for_large_schemas(db):
    for i in range(TABLE_LOOKUP_THRESHOLD):
        db._conn.execute(f"CREATE TABLE extra_{i} (id INTEGER)")
    llm = ScriptedLLM(json.dumps({"tables": ["products", "not_a_table"]}),
                      sql_reply("SELECT name FROM products"))
    res = make_agent(llm, db).ask("list products")
    assert res.ok and res.tables == ["products"]        # invented table name was dropped
    assert "extra_0" not in llm.prompts[1]               # SQL prompt only has the shortlisted table


@pytest.mark.parametrize("sql", [
    "SELECT * INTO stolen FROM customers", "SELECT dblink_exec('x', 'DROP TABLE users')",
    "SELECT * FROM orders FOR UPDATE", "SELECT set_config('a', 'b', false)",
    "WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x",
])
def test_parser_blocks_bypasses_the_regex_missed(sql):
    assert not GuardrailsEngine(GuardrailConfig(dialect="postgres")).check(sql).allowed


@pytest.mark.parametrize("sql", [
    "SELECT * FROM products WHERE name = 'a;b'",
    "WITH t AS (SELECT 1 AS s) SELECT s FROM t",
    "SELECT name FROM customers UNION SELECT name FROM suppliers",
])
def test_parser_allows_queries_the_regex_wrongly_blocked(sql):
    assert GuardrailsEngine(GuardrailConfig(dialect="postgres")).check(sql).allowed


def test_eval_matching():
    gold = [("Rug",), ("Lamp",)]
    assert rows_match(gold, [("Lamp", 2199), ("Rug", 4599)], ordered=False)   # extra column, any order
    assert not rows_match(gold, [("Lamp", 2199), ("Rug", 4599)], ordered=True)
    assert not rows_match(gold, [("Rug",)], ordered=False)
    assert rows_match([(13.3,)], [(13.30,)], ordered=False)
