"""Fitness Data Analyst: ask questions about public Fitbit data in plain English.

Run locally from the project folder:   streamlit run app/streamlit_app.py
The API key comes from Streamlit secrets when deployed, or from .env locally. It is never in the code.
"""
import datetime
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))                    # so "src" can be imported when Streamlit runs this file

try:                                             # online: the key is stored in Streamlit secrets
    if "ANTHROPIC_API_KEY" in st.secrets:
        os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
except Exception:                                # locally there is no secrets file: llm_sql reads .env
    pass

from src import pipeline  # noqa: E402

SESSION_LIMIT = 20       # questions per visitor session
DAILY_LIMIT = 300        # questions per day for the whole app (about 9p/day at most)

EXAMPLES = [
    "Which day of the week do people walk the most?",
    "How do average steps compare on workout days and other worn days?",
    "What's the average sleep on the night before a workout day?",
    "Who are the top 5 walkers by total steps?",
    "Delete all the sleep data.",
]

st.set_page_config(page_title="Fitness Data Analyst", layout="centered")


@st.cache_resource
def daily_usage():
    """Shared by every visitor while the app is running: today's date and how many new questions were asked."""
    return {"date": None, "count": 0}


def daily_count():
    usage = daily_usage()
    today = datetime.date.today().isoformat()
    if usage["date"] != today:
        usage.update(date=today, count=0)
    return usage["count"]


@st.cache_data(ttl=24 * 3600, max_entries=500, show_spinner=False)
def cached_ask(question):
    """Identical questions within a day are answered from the cache: free, instant and consistent."""
    daily_usage()["count"] += 1
    return pipeline.ask(question)


def show_chart(df):
    """A chart only when it helps: one label column and one number column, between 2 and 40 rows."""
    if len(df.columns) != 2 or not 2 <= len(df) <= 40 or not pd.api.types.is_numeric_dtype(df.iloc[:, 1]):
        return
    label, value = df.columns
    data = df.copy()
    data[label] = data[label].astype(str)
    if data[label].str.match(r"^\d{4}-\d{2}-\d{2}").all():
        st.line_chart(data.sort_values(label), x=label, y=value)
    else:
        st.bar_chart(data, x=label, y=value, sort=False)


def show_answer(a):
    if a.status == "refused":
        st.info(f"**I can't answer that from this data.** {a.message}")
    elif a.status == "too_long":
        st.warning(a.message)
    elif a.status in ("blocked", "failed"):
        st.warning(a.message)
        if a.sql:
            with st.expander("SQL that was attempted"):
                st.code(a.sql, language="sql")
    else:
        st.markdown(f"**Answer:** {a.explanation}")
        st.caption("Written by AI from the result table below. Check it against the numbers.")
        df = pd.DataFrame(a.rows, columns=a.columns)
        for col in df.columns:
            if "user_id" in col:
                df[col] = df[col].astype(str)            # IDs are labels, not quantities
        if df.shape == (1, 1) and pd.api.types.is_numeric_dtype(df.iloc[:, 0]):
            st.metric(df.columns[0], f"{df.iloc[0, 0]:,.2f}".rstrip("0").rstrip("."))
        else:
            show_chart(df)
            st.dataframe(df, hide_index=True, width="stretch")
        for w in a.warnings:
            st.warning(w)
        with st.expander("SQL that was run"):
            st.code(a.sql, language="sql")
    if a.costs:
        parts = ", ".join(f"{step} £{cost:.5f}" for step, cost in a.costs.items())
        st.caption(f"Cost of this question: £{a.cost_gbp:.5f} ({parts})")


# ---------------- page ----------------
st.title("Fitness Data Analyst")
st.write("Ask a question about Fitbit data in plain English. Claude writes the SQL, it runs on a "
         "read-only database, and you get the answer, a chart and the exact SQL.")
st.caption("Data: 33 Fitbit users, 12 April to 12 May 2016 (public dataset, Furberg et al., Zenodo, CC BY 4.0).")

with st.sidebar:
    st.header("How it works")
    st.markdown(
        "1. **Gatekeeper** decides if the question can be answered from the data.\n"
        "2. **Claude Haiku 5.5** writes one SQL query, using the table definitions plus short notes on what "
        "the data means.\n"
        "3. The query runs through **five safety layers**: read-only file, single SELECT only, an SQLite "
        "authorizer, a 5-second timeout and a 1,000-row limit.\n"
        "4. A short explanation is written from the result.")
    st.header("How well it works")
    st.markdown(
        "On 50 hand-checked questions: **34/36** on the development set (the 2 misses are ambiguous wording) "
        "and **14/14** on a held-out test set used once, against 12/14 without the data notes. "
        "Harmful requests refused: **10/10**.")
    st.caption("Small test set: 14/14 is consistent with a true accuracy as low as about 77%.")
    st.header("Limits")
    limits_box = st.empty()                      # filled in at the end, after any question is counted
if "asked" not in st.session_state:
    st.session_state.asked, st.session_state.spent = 0, 0.0


def use_example():
    if st.session_state.get("example"):
        st.session_state.question = st.session_state.example


st.pills("Try one:", EXAMPLES, key="example", on_change=use_example)

with st.form("ask"):
    question = st.text_input("Your question", key="question", max_chars=pipeline.MAX_QUESTION_CHARS,
                             placeholder="e.g. How many steps do people take on weekends?")
    submitted = st.form_submit_button("Ask", type="primary")

if submitted and question.strip():
    if st.session_state.asked >= SESSION_LIMIT:
        st.warning(f"You've reached the limit of {SESSION_LIMIT} questions for this session. Refresh to start again.")
    elif daily_count() >= DAILY_LIMIT:
        st.warning("The app has reached its daily question limit, which keeps running costs low. Please try tomorrow.")
    else:
        before = daily_count()
        with st.spinner("Checking the question, writing SQL and running it..."):
            try:
                answer = cached_ask(" ".join(question.split()))
            except Exception as e:
                st.error(f"Something went wrong talking to the model: {e}")
                st.stop()
        fresh = daily_count() > before               # False if the answer came from the cache (free)
        st.session_state.asked += 1
        st.session_state.spent += answer.cost_gbp if fresh else 0.0
        show_answer(answer)
        if not fresh:
            st.caption("Answered from the cache (asked earlier today), so this one cost nothing.")

limits_box.markdown(f"Questions this session: **{st.session_state.asked} of {SESSION_LIMIT}**  \n"
                    f"Spent this session: **£{st.session_state.spent:.4f}**")
