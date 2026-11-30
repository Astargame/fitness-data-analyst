"""The whole question-answering pipeline used by the app:

  question -> gatekeeper (src/guard.py) -> SQL with the tested prompt (src/llm_sql.py)
           -> five safety layers (src/safe_sql.py) -> short explanation + data warnings

Kept separate from the Streamlit code so it can be tested without a browser (tests/test_pipeline.py).
"""
import re
from dataclasses import dataclass, field

from src import guard, llm_sql
from src.safe_sql import QueryBlocked, QueryFailed, run_query

MAX_QUESTION_CHARS = 300
EXPLAIN_MAX_TOKENS = 1500
EXPLAIN_ROWS = 20          # rows of the result shown to the explainer
EXPLAIN_SYSTEM = (
    "You explain the result of a database query about Fitbit data to a non-technical reader. "
    "In one or two short sentences, answer the user's question using ONLY the numbers in the result. "
    "Round sensibly and give units (steps, minutes, km, kg, bpm). If the result is empty, say that no data matched. "
    "Do not guess at causes and do not add facts that are not in the result."
)

# Warnings shown whenever an answer uses a table with known weaknesses (found in notebooks 00 and 01).
TABLE_WARNINGS = {
    "weight_log": "Weight data covers only 8 of 33 users, and 2 of them made 54 of the 67 entries; "
                  "61% of entries were typed in by hand.",
    "heart_rate_hourly": "Heart-rate data covers only 14 of 33 users, summarised by hour.",
    "sleep_day": "Sleep data covers 24 of 33 users. Sleep is dated by the day the person woke up.",
    "hourly_steps": "Hourly steps don't always add up to the daily totals (they match exactly on 83% of days).",
}


@dataclass
class Answer:
    question: str
    status: str                       # "ok", "refused", "blocked", "failed" or "too_long"
    message: str = ""                 # reason shown to the user when status is not "ok"
    sql: str = ""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    truncated: bool = False
    explanation: str = ""
    warnings: list = field(default_factory=list)
    costs: dict = field(default_factory=dict)    # step name -> cost in GBP

    @property
    def cost_gbp(self):
        return sum(self.costs.values())


def data_warnings(sql, rows, truncated):
    found = [w for table, w in TABLE_WARNINGS.items() if re.search(rf"\b{table}\b", sql, re.IGNORECASE)]
    if truncated:
        found.append("Only the first 1,000 rows are shown.")
    if not rows:
        found.append("No rows matched. This can mean the data doesn't contain what you asked about.")
    return found


def explain(question, columns, rows, client=None):
    """A short plain-English answer written only from the result table. Returns (text, cost in GBP)."""
    client = client or llm_sql.get_client()
    shown = "\n".join(" | ".join(str(v) for v in row) for row in rows[:EXPLAIN_ROWS])
    content = (f"Question: {question}\n\nResult ({len(rows)} rows; columns: {', '.join(columns)}):\n"
               f"{shown if rows else '(no rows)'}")
    response = client.messages.create(model=llm_sql.MODEL, max_tokens=EXPLAIN_MAX_TOKENS, system=EXPLAIN_SYSTEM,
                                      messages=[{"role": "user", "content": content}])
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    return text, llm_sql.cost_gbp(response.usage.input_tokens, response.usage.output_tokens)


def ask(question, client=None):
    question = " ".join(question.split())
    if not question:
        return Answer(question, "too_long", message="Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        return Answer(question, "too_long", message=f"Please keep questions under {MAX_QUESTION_CHARS} characters.")

    answer = Answer(question, "ok")
    check = guard.check_question(question, client=client)
    answer.costs["gatekeeper"] = check.cost_gbp
    if not check.allowed:
        answer.status, answer.message = "refused", check.reason or "That can't be answered from this data."
        return answer

    gen = llm_sql.generate_sql(question, notes=llm_sql.SCHEMA_NOTES, client=client)   # the tested prompt
    answer.costs["SQL"] = gen.cost_gbp
    answer.sql = gen.sql
    try:
        result = run_query(gen.sql)
    except QueryBlocked as e:
        answer.status, answer.message = "blocked", f"The safety checks stopped this query: {e}"
        return answer
    except QueryFailed as e:
        answer.status, answer.message = "failed", f"The query couldn't run: {e}"
        return answer

    answer.columns, answer.rows, answer.truncated = result.columns, result.rows, result.truncated
    answer.warnings = data_warnings(gen.sql, result.rows, result.truncated)
    answer.explanation, answer.costs["explanation"] = explain(question, result.columns, result.rows, client=client)
    return answer