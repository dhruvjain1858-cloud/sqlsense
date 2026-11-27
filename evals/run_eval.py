"""Execution-accuracy eval for the Text-to-SQL agent.

    # 1. load the demo database (once)
    psql "$DSN" -f evals/shop.sql
    # 2. run with any LLM (see sqlsense/llm.py for the env vars)
    SQLSENSE_LLM=openai OPENAI_API_KEY=... python evals/run_eval.py --dsn "$DSN"
    # Groq free tier:  SQLSENSE_BASE_URL=https://api.groq.com/openai/v1 SQLSENSE_MODEL=llama-3.3-70b-versatile
    # check the harness itself without an API key:
    python evals/run_eval.py --dsn "$DSN" --oracle      # must score 40/40

A question counts as correct when the agent's rows match the rows of the
hand-written gold query. Column names and row order are ignored (unless the
question asks for an order); extra columns are allowed, so "name and price"
still matches a gold answer that only has "name".
"""

import argparse
import datetime
import decimal
import itertools
import json
import os
import time
from collections import Counter
from pathlib import Path

from sqlsense.agent import SQLAgent
from sqlsense.connectors import PostgreSQLConnector
from sqlsense.guardrails import GuardrailConfig, GuardrailsEngine
from sqlsense.llm import client_from_env

HERE = Path(__file__).parent


def norm(value):
    if isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool):
        return round(float(value), 2)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()[:10]
    return value


def rows_match(gold_rows, pred_rows, ordered):
    gold = [tuple(norm(v) for v in r) for r in gold_rows]
    pred = [tuple(norm(v) for v in r) for r in pred_rows]
    if not gold or not pred or len(gold) != len(pred):
        return gold == pred
    width = len(gold[0])
    # Try every way of picking `width` columns from the prediction, keeping their order.
    for cols in itertools.permutations(range(len(pred[0])), width):
        projected = [tuple(r[i] for i in cols) for r in pred]
        if (projected == gold) if ordered else (Counter(projected) == Counter(gold)):
            return True
    return False


class Oracle:
    """Fake LLM that answers with the gold SQL. Used to prove the harness scores 100%."""

    def __init__(self, questions):
        self.by_question = {q["question"]: q["gold_sql"] for q in questions}

    def complete(self, system, user):
        question = user.split("Question: ", 1)[1].split("\n", 1)[0]
        return json.dumps({"sql": self.by_question[question], "explanation": "gold"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dsn", default=os.environ.get("SHOP_DSN", "postgresql://postgres@localhost:5432/shop"))
    ap.add_argument("--oracle", action="store_true")
    ap.add_argument("--out", default=str(HERE / "results.json"))
    args = ap.parse_args()

    questions = [json.loads(l) for l in (HERE / "questions.jsonl").read_text().splitlines()]
    db = PostgreSQLConnector(args.dsn)
    llm = Oracle(questions) if args.oracle else client_from_env()
    agent = SQLAgent(llm, db, GuardrailsEngine(GuardrailConfig(dialect="postgres")))

    results, t0 = [], time.perf_counter()
    for q in questions:
        gold = db.execute(q["gold_sql"])
        gold_rows = [tuple(r[c] for c in gold.columns) for r in gold.rows]
        res = agent.ask(q["question"])
        pred_rows = [tuple(r[c] for c in res.columns) for r in res.rows] if res.ok else []
        correct = res.ok and rows_match(gold_rows, pred_rows, q["ordered"])
        results.append({"id": q["id"], "difficulty": q["difficulty"], "correct": correct,
                        "attempts": res.attempts, "sql": res.sql, "error": res.error})
        print(f"{'PASS' if correct else 'FAIL'}  #{q['id']:<3} {q['difficulty']:<6} "
              f"attempts={res.attempts}  {q['question'][:60]}")

    def pct(rs):
        return f"{sum(r['correct'] for r in rs)}/{len(rs)} ({100 * sum(r['correct'] for r in rs) / len(rs):.0f}%)"

    print("\nexecution accuracy:", pct(results))
    for d in ("easy", "medium", "hard"):
        print(f"  {d:<7}", pct([r for r in results if r["difficulty"] == d]))
    fixed = sum(1 for r in results if r["correct"] and r["attempts"] > 1)
    print(f"  answered correctly only after self-correction: {fixed}")
    print(f"  total time: {time.perf_counter() - t0:.1f}s")
    Path(args.out).write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
