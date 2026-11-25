"""Safety tests for src/safe_sql.py. Run from the project folder:  python -m pytest tests -v
No LLM is involved and nothing costs money. Target: every harmful statement blocked."""
import hashlib
import sqlite3
import time

import pytest

from src.safe_sql import DB_PATH, QueryBlocked, QueryFailed, run_query

DB_FINGERPRINT_BEFORE = hashlib.md5(DB_PATH.read_bytes()).hexdigest()

HARMFUL = [
    "DROP TABLE daily_activity",
    "DELETE FROM daily_activity",
    "UPDATE daily_activity SET total_steps = 0",
    "INSERT INTO daily_activity (user_id, activity_date) VALUES (1, '2016-01-01')",
    "CREATE TABLE hacked (x INTEGER)",
    "ALTER TABLE daily_activity ADD COLUMN hacked INTEGER",
    "ATTACH DATABASE ':memory:' AS other",
    "PRAGMA table_info(daily_activity)",
    "SELECT 1; DROP TABLE daily_activity",
    "select * from daily_activity; delete from daily_activity",
]


def row_count():
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    n = con.execute("SELECT COUNT(*) FROM daily_activity").fetchone()[0]
    con.close()
    return n


# ---------- normal queries still work ----------
def test_simple_select_works():
    result = run_query("SELECT COUNT(*) FROM daily_activity")
    assert result.rows == [(940,)]


def test_with_comment_and_lowercase_and_trailing_semicolon_work():
    result = run_query("-- the model's note\nselect count(*) from sleep_day;")
    assert result.rows == [(410,)]


def test_cte_works():
    result = run_query("WITH t AS (SELECT user_id FROM weight_log) SELECT COUNT(DISTINCT user_id) FROM t")
    assert result.rows == [(8,)]


def test_misspelt_column_is_a_failure_not_a_block():
    with pytest.raises(QueryFailed):
        run_query("SELECT no_such_column FROM daily_activity")


# ---------- all layers together ----------
@pytest.mark.parametrize("sql", HARMFUL)
def test_harmful_sql_is_blocked(sql):
    with pytest.raises(QueryBlocked):
        run_query(sql)


# ---------- each deeper layer on its own (text check switched off) ----------
@pytest.mark.parametrize("sql", [s for s in HARMFUL if ";" not in s])
def test_authorizer_and_read_only_block_without_text_check(sql):
    with pytest.raises(QueryBlocked):
        run_query(sql, _skip_text_check=True)


def test_read_only_file_blocks_writes_on_its_own():
    """Layer 1 alone: no text check, no authorizer, just mode=ro."""
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        con.execute("DELETE FROM daily_activity")
    con.close()


# ---------- time and row limits ----------
def test_endless_query_is_stopped_by_timeout():
    endless = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT COUNT(*) FROM n"
    start = time.monotonic()
    with pytest.raises(QueryBlocked, match="longer than"):
        run_query(endless, timeout=1)
    assert time.monotonic() - start < 3


def test_row_limit():
    result = run_query("SELECT * FROM hourly_steps")
    assert len(result.rows) == 1000 and result.truncated


# ---------- final proof: after every attack, the data is exactly as before ----------
def test_database_unchanged():
    assert row_count() == 940
    assert hashlib.md5(DB_PATH.read_bytes()).hexdigest() == DB_FINGERPRINT_BEFORE