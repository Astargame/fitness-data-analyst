"""Run a method over a set of questions, score every answer, and save results as it goes.

Safe to re-run: results are appended to eval/results/<run_name>.jsonl one question at a time,
and questions already in that file are skipped. An API error is printed and NOT saved,
so simply running again retries it.
"""
import json
import re
from collections import Counter
from pathlib import Path

from src import llm_sql
from src.safe_sql import QueryBlocked, QueryFailed, run_query
from src.scoring import score

PROJECT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT / "eval" / "results"

STOPWORDS = {"the", "a", "an", "of", "in", "on", "for", "to", "and", "is", "are", "was", "what", "which",
             "how", "many", "each", "per", "with", "by", "did", "does", "do", "as", "from", "at", "that",
             "their", "have", "has", "number", "give", "data"}


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS}


def retrieval_sql(question, pool):
    """Retrieval baseline (no LLM): copy the gold SQL of the pool question sharing the most words.
    `pool` is a list of question dicts that must NOT include the question being answered."""
    target = _words(question["question"])
    best = max(pool, key=lambda q: (len(target & _words(q["question"])), q["id"]))
    return best["sql"], best["id"]


def load_results(run_name):
    path = RESULTS_DIR / f"{run_name}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run_eval(run_name, questions, method="llm", retrieval_pool=None, schema=None, notes=None,
             system=llm_sql.SYSTEM_BASELINE):
    """method: "llm" (Claude) or "retrieval" (no LLM). notes=None is the schema-only baseline;
    notes=llm_sql.SCHEMA_NOTES adds the column descriptions and definitions.
    system=llm_sql.SYSTEM_WITH_REFUSAL lets the model refuse (Stage 5)."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{run_name}.jsonl"
    done = {r["id"] for r in load_results(run_name)}
    schema = schema or llm_sql.schema_text()
    todo = [q for q in questions if q["id"] not in done]
    print(f"{run_name}: {len(done)} already done, {len(todo)} to run")

    for i, q in enumerate(todo, 1):
        record = {"run": run_name, "method": method, "id": q["id"], "category": q["category"],
                  "difficulty": q["difficulty"], "question": q["question"],
                  "input_tokens": 0, "output_tokens": 0, "cost_gbp": 0.0, "gen_seconds": 0.0}
        try:
            if method == "llm":
                gen = llm_sql.generate_sql(q["question"], schema=schema, notes=notes, system=system)
                record.update(sql=gen.sql, raw_text=gen.raw_text, input_tokens=gen.input_tokens,
                              output_tokens=gen.output_tokens, cost_gbp=gen.cost_gbp,
                              gen_seconds=gen.seconds, model=llm_sql.MODEL, with_notes=bool(notes),
                              stop_reason=gen.stop_reason, refusal=gen.refusal,
                              refusal_allowed=system != llm_sql.SYSTEM_BASELINE)
            else:
                pool = [p for p in retrieval_pool if p["id"] != q["id"]]     # never copy its own answer
                record["sql"], record["copied_from"] = retrieval_sql(q, pool)
        except Exception as e:                       # API problem: report, don't save, retry next run
            print(f"  [{i}/{len(todo)}] {q['id']:8s} API ERROR (not saved, re-run to retry): {e}")
            continue

        gold = run_query(q["sql"]).rows
        if record.get("refusal") is not None:            # the model chose not to write SQL
            record.update(status="refused", correct=False, reason="model refused")
            with path.open("a") as f:
                f.write(json.dumps(record, default=str) + "\n")
            print(f"  [{i}/{len(todo)}] {q['id']:8s} REFUSED {record['refusal'][:60]}")
            continue
        try:
            pred = run_query(record["sql"])
            record.update(status="ok", pred_preview=[list(r) for r in pred.rows[:5]], n_rows=len(pred.rows))
            correct, reason = score(gold, pred.rows, ordered=q["ordered"])
        except QueryBlocked as e:
            record.update(status="blocked", error=str(e))
            correct, reason = False, "blocked"
        except QueryFailed as e:
            record.update(status="failed", error=str(e))
            correct, reason = False, "SQL error"
        record.update(correct=correct, reason=reason)

        with path.open("a") as f:                     # save immediately, one line per question
            f.write(json.dumps(record, default=str) + "\n")
        print(f"  [{i}/{len(todo)}] {q['id']:8s} {'CORRECT' if correct else 'wrong  '} "
              f"{reason:40.40s} £{record['cost_gbp']:.5f}")
    return load_results(run_name)


def summarise(records):
    n = len(records)
    if n == 0:
        return {}
    statuses = Counter(r["status"] for r in records)
    return {
        "questions": n,
        "correct": sum(r["correct"] for r in records),
        "accuracy_%": round(100 * sum(r["correct"] for r in records) / n, 1),
        "valid_sql_%": round(100 * statuses.get("ok", 0) / n, 1),
        "blocked": statuses.get("blocked", 0),
        "sql_errors": statuses.get("failed", 0),
        "refused": statuses.get("refused", 0),
        "avg_input_tokens": round(sum(r["input_tokens"] for r in records) / n),
        "avg_output_tokens": round(sum(r["output_tokens"] for r in records) / n),
        "total_cost_£": round(sum(r["cost_gbp"] for r in records), 4),
        "cost_per_question_p": round(100 * sum(r["cost_gbp"] for r in records) / n, 4),
        "avg_seconds": round(sum(r["gen_seconds"] for r in records) / n, 2),
        "hit_token_limit": sum(r.get("stop_reason") == "max_tokens" for r in records),
    }
