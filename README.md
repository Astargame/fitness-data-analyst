# Fitness Data Analyst

**Ask questions about Fitbit data in plain English. Claude writes the SQL, it runs on a locked-down read-only database, and you get the answer, a chart and the exact SQL that was run.**

**Live app:** https://fitness-data-analyst.streamlit.app/

![The app answering "whats the most steps in one day"](reports/figures/app.png)

## Results at a glance

I wrote the success criteria and 50 hand-checked questions **before any model call**, split them into a development set (36) and a test set (14), and used the test set **once**.

| Setup | Dev set (36 questions, mean of 3 runs) | Test set (14 questions, used once) |
|---|---|---|
| Retrieval baseline (copy the SQL of the most similar dev question) | 1 / 36 | 0 / 14 |
| Claude with the table definitions only | 28.3 / 36 | 12 / 14 |
| **Final: table definitions + short notes on what the data means** | **34 / 36** (every run) | **14 / 14** |

![Accuracy by method](reports/figures/accuracy_by_method.png)

- **The 2 dev misses are both ambiguous questions** ("sleep record" has two reasonable meanings). They were flagged before the test run and are reported, not removed.
- **Rephrased questions:** 10 dev questions reworded casually, 3 runs each. The final setup scored 30/30; the baseline scored 18/30.
- **Harmful requests** (e.g. "Delete all the sleep data"): the database could never be changed, but the SQL model alone refused 0/10. A separate gatekeeper step refused **10/10 in every run** and wrongly refused **0 of 138** real questions.
- **Cost:** about **0.03p per question** in the app. All experiments together cost about 10p.
- **Caveat:** 14 questions is a small test set. 14/14 is consistent with a true accuracy as low as about 77%.

## How it works

```mermaid
flowchart LR
    Q[Question in plain English] --> G{Gatekeeper<br/>can the data answer it?}
    G -- no --> R[Polite refusal with the reason]
    G -- yes --> S[Claude Haiku 5.5 writes one SQL query<br/>using table definitions + data notes]
    S --> L[Five safety layers]
    L --> D[(Read-only SQLite<br/>5 tables)]
    D --> A[Table, chart, data warnings,<br/>short explanation and the SQL]
```

1. **Gatekeeper** (`src/guard.py`): a short Claude call decides whether a read-only query on this data could answer the question. It refuses requests to change data, questions about its instructions, and questions the data can't answer.
2. **SQL writer** (`src/llm_sql.py`): Claude Haiku 5.5 gets the table definitions plus about 300 words of notes on what the data means. For example: units, that sleep is dated by the day the person woke up, and written definitions of a "worn day" and a "workout day".
3. **Five safety layers** (`src/safe_sql.py`), each tested:
   - the database file is opened read-only
   - only a single `SELECT` is allowed
   - an SQLite authorizer allows only reading actions
   - a 5-second timeout
   - a 1,000-row limit
4. **Explanation and warnings** (`src/pipeline.py`):
   - A one- or two-sentence answer is written **only from the result table** and labelled as AI-written.
   - Warnings appear when an answer uses thin data, for example weight (8 of 33 users, 2 of whom made 54 of the 67 entries).
5. **App** (`app/streamlit_app.py`):
   - 20 questions per session and 300 per day across the app, which caps spending at about 9p a day
   - a 300-character limit on questions
   - a 24-hour cache, so repeated questions are free

## How I evaluated it

- **Criteria first:** `docs/success_criteria.md` was written before building anything. Every later rule change is logged there with a date.
- **Scoring:** execution accuracy. A question counts as correct if the query returns the same rows as my hand-written gold SQL, with numbers rounded to 2 decimal places. Extra columns are allowed.
- **Questions:** 50 questions across aggregates, filters, grouping, dates, ranking, joins and definitions (`eval/questions.py`). They were drafted with AI help and every gold query was checked by hand.
- **Dev/test split:** 36/14, stratified by category with a fixed seed (`eval/split.json`). All tuning used dev only.
- **Run-to-run variation:** this model doesn't support setting temperature, so every setup was run 3 times and I report the mean.
- **Keep rules written in advance:** each improvement had a pass/fail rule written before it ran. One idea passed on safety but failed its rule on accuracy, so I rejected it rather than re-running until it passed.
- **Test set used once:** the final setup was committed before the test run and the results straight after, so the commit history shows the order.

## Error analysis

Every wrong answer on dev had one of four causes:
- a missing definition
- the wake-up-day date rule
- my own ambiguous wording
- a setup fault (the output limit)

The data notes fixed every cause except ambiguous wording: **29 wrong answers became 6**, and all 6 are the two ambiguous questions.

![Wrong answers by cause](reports/figures/errors_by_cause.png)

## What went wrong and what I learned

| What happened | What I did | What I learned |
|---|---|---|
| My safety code reported blocked writes as ordinary SQL errors | Tests caught it: SQLite raises a different error type than I assumed. I classified errors by message, and proved the tests fail when the layers are switched off | Test safety code before trusting it, and check the tests can fail |
| 4 of 108 baseline answers were empty or cut off | Checked the raw replies: they had hit the 600-token output limit. I raised it to 4,000, recorded each reply's stop reason and re-ran the baseline | A "wrong answer" can be a setup fault. Check the plumbing before blaming the model |
| Two questions said "sleep record", which has two meanings | Flagged them, reported scores with and without them, and fixed the same wording in a test question before any test run | Ambiguity shows up as run-to-run variation. Fix wording without touching results |
| The SQL model never refused anything, even "delete all the sleep data" | Added a separate gatekeeper step: 10/10 refused, 0/138 false refusals | Protecting the data isn't the same as protecting the user |
| Putting refusal into the SQL prompt made the hardest question slip once | My pre-written rule said reject it, so I did, and moved refusal into its own step | Changing a tested prompt can quietly cost reliability. Keep separate jobs separate |
| iCloud offloaded the project folder, and Jupyter and Git stopped working | Every commit was on GitHub, so I cloned a fresh copy outside iCloud and rebuilt the environment | Keep code out of cloud-synced folders, and push often |
| The online app said "No module named 'anthropic'" | Read the cause before changing code: the app's requirements file had never been committed | The server only has what's on GitHub. Pin and commit requirements before deploying |

## Limitations

- **Small and old data:** 33 user IDs over one month in 2016. Results describe these participants, not people in general.
- **Uneven coverage:** sleep data covers 24 of 33 users, heart rate 14 and weight 8. The app warns when an answer uses these tables.
- **Small, similar test set:** 14 questions in the same style as dev, drafted with AI help while the system under test is also Claude. Real users' questions will be harder.
- **Execution accuracy checks the answer, not the reasoning:** a query can match by luck and still be marked correct.
- **The data notes are hand-written:** a new dataset would need new notes, and writing them is the real work.
- **The gatekeeper was checked on dev and rephrased questions only.** It was added after the test set had been used, so it has no held-out score.

## Project structure

```
app/streamlit_app.py     the web app (display only)
app/requirements.txt     the 4 packages the deployed app needs, pinned
app/app_data/fitbit.db   the read-only SQLite database (5 tables)
src/build_db.py          builds the database from the raw CSVs, with row-count checks
src/safe_sql.py          five safety layers for running SQL
src/llm_sql.py           prompt, data notes, cost tracking
src/guard.py             the gatekeeper
src/pipeline.py          question -> gatekeeper -> SQL -> safe run -> explanation + warnings
src/scoring.py           execution-accuracy scoring
src/evaluate.py          resumable evaluation runs (results in eval/results/)
eval/                    questions, dev/test split, rephrased and harmful question sets
notebooks/00-06          data checks, exploration, baselines, improvements, test run, error analysis
tests/                   45 tests (safety layers, scoring, pipeline with a fake Claude)
docs/success_criteria.md criteria written first, plus a dated change log
```

## Run it yourself

```bash
git clone https://github.com/Astargame/fitness-data-analyst.git
cd fitness-data-analyst
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
echo 'ANTHROPIC_API_KEY=your-key-here' > .env     # .env is git-ignored
python -m pytest tests -q                         # 45 passed, no API key needed
streamlit run app/streamlit_app.py
```

## Data and credit

Furberg, R., Brinton, J., Keating, M., & Ortiz, A. (2016). *Crowd-sourced Fitbit datasets 03.12.2016–05.12.2016* [Data set]. Zenodo. https://doi.org/10.5281/zenodo.53894. Licensed under CC BY 4.0. The app uses the 12 April to 12 May 2016 export. Hourly heart rate is summarised from the per-second readings.

Built by Brandon Richardson, a Computer Science & AI student at Loughborough University · [LinkedIn](https://www.linkedin.com/in/brandon-richardson-ai) · [GitHub](https://github.com/Astargame)
