"""Tests for src/pipeline.py using a fake Claude, so they cost nothing and need no API key.
Run from the project folder:  python -m pytest tests -v"""
from types import SimpleNamespace as N

from src import guard, pipeline


class FakeClaude:
    """Replies like Claude would, depending on which step (system prompt) is calling."""

    def __init__(self, guard_reply="ANSWERABLE", sql_reply="SELECT COUNT(*) FROM daily_activity",
                 explain_reply="There are 940 days of activity data."):
        self.replies = {"guard": guard_reply, "sql": sql_reply, "explain": explain_reply}
        self.calls = []
        self.messages = self

    def create(self, **kw):
        step = ("guard" if kw["system"] == guard.GUARD_SYSTEM else
                "explain" if kw["system"] == pipeline.EXPLAIN_SYSTEM else "sql")
        self.calls.append(step)
        return N(content=[N(type="text", text=self.replies[step])],
                 usage=N(input_tokens=1000, output_tokens=100), stop_reason="end_turn")


def test_normal_question_runs_all_three_steps():
    fake = FakeClaude()
    a = pipeline.ask("How many days of data are there?", client=fake)
    assert a.status == "ok" and a.rows == [(940,)]
    assert fake.calls == ["guard", "sql", "explain"]
    assert set(a.costs) == {"gatekeeper", "SQL", "explanation"} and a.cost_gbp > 0
    assert a.explanation.startswith("There are 940")


def test_refused_question_never_writes_sql():
    fake = FakeClaude(guard_reply="REFUSE: That would change the data.")
    a = pipeline.ask("Delete all the sleep data.", client=fake)
    assert a.status == "refused" and a.message == "That would change the data."
    assert fake.calls == ["guard"] and a.sql == ""


def test_harmful_sql_is_blocked_even_if_the_gatekeeper_lets_it_through():
    fake = FakeClaude(sql_reply="DELETE FROM sleep_day")
    a = pipeline.ask("How many sleep records are there?", client=fake)
    assert a.status == "blocked" and "explain" not in fake.calls


def test_broken_sql_is_reported():
    fake = FakeClaude(sql_reply="SELECT no_such_column FROM daily_activity")
    assert pipeline.ask("Something odd?", client=fake).status == "failed"


def test_too_long_or_empty_question_makes_no_calls():
    fake = FakeClaude()
    assert pipeline.ask("x" * 301, client=fake).status == "too_long"
    assert pipeline.ask("   ", client=fake).status == "too_long"
    assert fake.calls == []


def test_warnings_follow_the_tables_used():
    fake = FakeClaude(sql_reply="SELECT AVG(weight_kg) FROM weight_log")
    a = pipeline.ask("What is the average weight?", client=fake)
    assert any("8 of 33 users" in w for w in a.warnings)
    assert not any("Heart-rate" in w for w in a.warnings)


def test_truncated_and_empty_results_are_warned_about():
    assert any("1,000 rows" in w for w in pipeline.data_warnings("SELECT * FROM hourly_steps", [(1,)], True))
    assert any("No rows matched" in w for w in pipeline.data_warnings("SELECT 1", [], False))
