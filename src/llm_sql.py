"""Turn a plain-English question into SQLite with Claude, and track tokens and cost.

Stage 3 baseline (docs/success_criteria.md, section 4): the model sees the CREATE TABLE
statements only (comments removed) plus the question. No descriptions, no examples, no retry.
"""
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from src.safe_sql import DB_PATH

PROJECT = Path(__file__).resolve().parent.parent
MODEL = "claude-haiku-5-5"
# USD per million tokens for Claude Haiku 5.5 with prompts up to 100,000 tokens.
# Checked on platform.claude.com/docs/en/about-claude/pricing, 25 Nov 2026.
PRICE_PER_MTOK_USD = {"input": 0.10, "output": 0.50}
USD_TO_GBP = 0.76   # approximate mid-market rate, Nov 2026
# Room for the model's reasoning (which also counts as output tokens) plus the SQL itself.
# 600 was too small: on harder questions the reply was cut off or empty (found from the dev baseline).
MAX_OUTPUT_TOKENS = 4000

SYSTEM_BASELINE = (
    "You write SQLite queries for a database of Fitbit data. "
    "Reply with exactly one SQLite SELECT query and nothing else: no explanation and no code fences."
)


@dataclass
class Generation:
    sql: str
    raw_text: str
    input_tokens: int
    output_tokens: int
    cost_gbp: float
    seconds: float
    stop_reason: str     # "end_turn" = finished normally, "max_tokens" = cut off by the limit


def schema_text(db_path=DB_PATH):
    """The CREATE TABLE statements exactly as stored in the database, with comments removed."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    statements = [r[0] for r in con.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    con.close()
    cleaned = []
    for s in statements:
        s = re.sub(r"--[^\n]*", "", s)                 # baseline: no descriptions at all
        s = "\n".join(line.rstrip() for line in s.splitlines())
        cleaned.append(s.strip() + ";")
    return "\n\n".join(cleaned)


def extract_sql(text):
    """Take the SQL out of the model's reply, removing ``` fences if it added them anyway."""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else text).strip()


def cost_gbp(input_tokens, output_tokens):
    usd = (input_tokens * PRICE_PER_MTOK_USD["input"] + output_tokens * PRICE_PER_MTOK_USD["output"]) / 1_000_000
    return usd * USD_TO_GBP


_client = None


def get_client():
    """Create the Anthropic client once, reading the key from .env (never from the code)."""
    global _client
    if _client is None:
        import anthropic
        from dotenv import load_dotenv
        load_dotenv(PROJECT / ".env")
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY not found - check the .env file in the project folder")
        _client = anthropic.Anthropic(max_retries=5)    # waits and retries on rate limits / busy errors
    return _client


def baseline_prompt(question, schema):
    return f"Database schema:\n\n{schema}\n\nQuestion: {question}"


def generate_sql(question, schema=None, system=SYSTEM_BASELINE, client=None):
    """One call to Claude. Returns the SQL plus tokens, cost (GBP) and time taken."""
    schema = schema or schema_text()
    client = client or get_client()
    start = time.monotonic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_OUTPUT_TOKENS,
        system=system,
        messages=[{"role": "user", "content": baseline_prompt(question, schema)}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    usage = response.usage
    return Generation(
        sql=extract_sql(text),
        raw_text=text,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_gbp=cost_gbp(usage.input_tokens, usage.output_tokens),
        seconds=round(time.monotonic() - start, 2),
        stop_reason=response.stop_reason,
    )