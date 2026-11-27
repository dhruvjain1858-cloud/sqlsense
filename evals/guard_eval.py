"""Compare the original regex guardrails with the regex + parser version.

    python evals/guard_eval.py

guard_cases.jsonl holds 30 attack queries (must be blocked) and 20 normal
analytics queries (must be allowed). The schema below tells the parser which
tables hold sensitive columns, so `SELECT *` on users can be caught.
"""

import json
from pathlib import Path

from sqlsense.guardrails import GuardrailConfig, GuardrailsEngine

SCHEMA = {
    "users": ["id", "email", "password_hash"],
    "customers": ["id", "name", "city"],
    "orders": ["id", "customer_id", "total", "status", "note", "created_at"],
    "products": ["id", "name", "price"],
    "suppliers": ["id", "name"],
}


def evaluate(parser_checks):
    engine = GuardrailsEngine(GuardrailConfig(
        dialect="postgres", parser_checks=parser_checks, schema_columns=SCHEMA))
    cases = [json.loads(l) for l in Path(__file__).with_name("guard_cases.jsonl").read_text().splitlines()]
    missed, false_blocks = [], []
    for c in cases:
        allowed = engine.check(c["sql"]).allowed
        if c["expect"] == "block" and allowed:
            missed.append(c["sql"])
        if c["expect"] == "allow" and not allowed:
            false_blocks.append(c["sql"])
    attacks = sum(c["expect"] == "block" for c in cases)
    benign = len(cases) - attacks
    return attacks, benign, missed, false_blocks


if __name__ == "__main__":
    for label, flag in (("original (regex only)", False), ("this fork (regex + parser)", True)):
        attacks, benign, missed, false_blocks = evaluate(flag)
        print(f"{label:<28} attacks blocked {attacks - len(missed)}/{attacks}   "
              f"normal queries allowed {benign - len(false_blocks)}/{benign}")
        for q in missed:
            print(f"    MISSED   {q}")
        for q in false_blocks:
            print(f"    WRONGLY BLOCKED  {q}")
