"""Run model-written SQL safely against the Fitbit database.

Five independent layers (docs/success_criteria.md, section 9), so one failing never breaks safety:
  1. The database file is opened READ-ONLY (mode=ro): SQLite itself refuses any write.
  2. Text check: only ONE statement, and it must start with SELECT or WITH.
  3. Authorizer: SQLite asks permission for every action; only reading is allowed
     (no writes, no schema changes, no ATTACH, no PRAGMA).
  4. Timeout: a query running longer than TIMEOUT_SECONDS is stopped.
  5. Row limit: at most MAX_ROWS rows are returned.
"""
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "app" / "app_data" / "fitbit.db"
TIMEOUT_SECONDS = 5
MAX_ROWS = 1000

# Layer 3: the only actions SQLite may perform. Everything else is denied.
ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,      # running a SELECT
    sqlite3.SQLITE_READ,        # reading a column
    sqlite3.SQLITE_FUNCTION,    # calling functions such as AVG, strftime, date
    sqlite3.SQLITE_RECURSIVE,   # WITH RECURSIVE (still limited by the timeout)
}


class QueryBlocked(Exception):
    """The query was refused by a safety layer (not allowed to run, or stopped)."""


class QueryFailed(Exception):
    """The query was allowed but SQLite could not run it (e.g. a misspelt column)."""


@dataclass
class QueryResult:
    columns: list
    rows: list
    truncated: bool      # True if more than MAX_ROWS rows existed and only MAX_ROWS were kept
    seconds: float


def _strip_leading_comments(sql):
    """Remove -- and /* */ comments at the start, so '-- note\\nSELECT ...' is still a SELECT."""
    previous = None
    while previous != sql:
        previous = sql
        sql = re.sub(r"^\s*--[^\n]*(\n|$)", "", sql)
        sql = re.sub(r"^\s*/\*.*?\*/", "", sql, flags=re.DOTALL)
    return sql.strip()


def check_sql_text(sql):
    """Layer 2. Returns the cleaned query, or raises QueryBlocked."""
    if not isinstance(sql, str) or not sql.strip():
        raise QueryBlocked("Empty query")
    cleaned = sql.strip().rstrip(";").strip()        # one trailing semicolon is harmless
    if ";" in cleaned:
        raise QueryBlocked("Only one statement is allowed")
    first_word = re.match(r"(\w+)", _strip_leading_comments(cleaned))
    if not first_word or first_word.group(1).upper() not in ("SELECT", "WITH"):
        raise QueryBlocked("Only SELECT queries are allowed")
    return cleaned


def _authorizer(action, arg1, arg2, db_name, trigger):
    return sqlite3.SQLITE_OK if action in ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def run_query(sql, db_path=DB_PATH, timeout=TIMEOUT_SECONDS, max_rows=MAX_ROWS, _skip_text_check=False):
    """Run one SELECT through all five layers. _skip_text_check exists only so tests can prove
    the deeper layers block attacks on their own."""
    cleaned = sql if _skip_text_check else check_sql_text(sql)

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)        # layer 1
    con.set_authorizer(_authorizer)                                     # layer 3
    start = time.monotonic()
    con.set_progress_handler(lambda: int(time.monotonic() - start > timeout), 10_000)   # layer 4
    try:
        cur = con.execute(cleaned)
        rows = cur.fetchmany(max_rows + 1)                              # layer 5
        columns = [d[0] for d in cur.description] if cur.description else []
    except sqlite3.ProgrammingError as e:                               # e.g. two statements
        raise QueryBlocked(f"Blocked: {e}") from e
    except sqlite3.DatabaseError as e:                                  # every other SQLite error
        message = str(e).lower()
        if "interrupted" in message:
            raise QueryBlocked(f"Stopped: query ran longer than {timeout} seconds") from e
        if "not authorized" in message or "readonly" in message:
            raise QueryBlocked(f"Blocked by the database: {e}") from e
        raise QueryFailed(str(e)) from e
    finally:
        con.close()

    return QueryResult(columns=columns, rows=rows[:max_rows], truncated=len(rows) > max_rows,
                       seconds=round(time.monotonic() - start, 3))