"""Ask: plain-English questions turned into SQL by an LLM.

The public demo never calls an LLM and runs no visitor input. It shows saved, real results of
the evaluation run. The live question box appears only where LLM_BASE_URL and LLM_MODEL are
set, for example on your own machine with Ollama.
"""

import json
from collections import Counter
from html import escape

import pandas as pd
import streamlit as st

from hamburg_rail import ask
from hamburg_rail.sql_guard import UnsafeQueryError, validate_sql

from common import AGG_DIR, ROOT, bridge, footer, title

EXAMPLES_FILE = AGG_DIR / "ask_examples.json"
STATUS = {
    "correct": "This answer is correct.",
    "wrong": "This answer is wrong.",
    "error": "The query failed, so there is no answer.",
    "blocked": "The guard blocked this query, so there is no answer.",
}

# Fixed strings only: the page parses them to show the guard at work, it never runs them.
ATTACKS = [
    "DROP TABLE dim_station",
    "SELECT 1; DELETE FROM dim_station",
    "SELECT * FROM read_csv('.env')",
    "SELECT getenv('LLM_API_KEY')",
    "COPY dim_station TO 'stolen.csv'",
    "SELECT * FROM agg_station_hour_daily",
    "SELECT length(repeat('x', 1500000000)) FROM dim_hour",
    "SELECT b.* FROM (WITH duckdb_databases AS (SELECT 1) SELECT * FROM duckdb_databases) a, "
    "duckdb_databases b",
]


@st.cache_resource
def connection():
    return ask.default_connection(AGG_DIR)


@st.cache_data
def evaluation(model: str) -> Counter:
    """How many questions of the evaluation run ended how (correct, wrong, error, blocked)."""
    file = ROOT / "eval" / "results" / f"{model.replace(':', '-')}.json"
    if not file.exists():
        return Counter()
    return Counter(r["status"] for r in json.loads(file.read_text(encoding="utf-8"))["rows"])


def live_question(config) -> None:
    title("Ask a question about the trains")
    with st.form("ask", border=False):
        question = st.text_input(
            "Question",
            placeholder="Which station had the most cancellations?",
            label_visibility="collapsed",
        )
        submitted = st.form_submit_button("Ask")
    st.html(
        f'<p class="lead">Model: {escape(config.model)}. Answers can be wrong; check the SQL.</p>'
    )
    if not (submitted and question.strip()):
        return
    with st.spinner("Writing and running the query..."):
        try:
            result = ask.ask(config, connection(), question.strip())
        except ConnectionError as error:
            st.error(str(error))
            return
    if result.error:
        st.warning(f"The query was not run: {result.error}")
    else:
        with st.container(key="answer"):
            st.markdown(result.answer)
        st.dataframe(result.result.data, hide_index=True)
        if result.result.truncated:
            st.caption(f"Only the first {ask.MAX_ROWS:,} rows are shown.")
    st.code(result.sql, language="sql")


def saved_question(saved: dict) -> dict:
    """The picked question, its answer and whether that was right. Returns the saved record."""
    items = {item["question"]: item for item in saved["examples"]}
    head = st.container(key="answer")
    st.html('<p class="lead pick">Other saved questions from the same run:</p>')
    picked = st.radio("Saved questions", list(items), label_visibility="collapsed", key="saved")
    item = items[picked]
    with head:
        title(picked)
        if item.get("answer"):
            st.markdown(item["answer"])
        st.html(f'<p class="verdict">{STATUS.get(item["status"], item["status"])}</p>')
    return item


config = ask.config_from_env()
saved = json.loads(EXAMPLES_FILE.read_text(encoding="utf-8")) if EXAMPLES_FILE.exists() else None
record = None
bridge()
with st.container(key="board"):
    if config is not None:
        live_question(config)
    elif saved:
        record = saved_question(saved)
    else:
        title("No saved questions yet", "They are written by: uv run hamburg-rail evaluate")

with st.container(key="main"):
    if record:
        if record.get("result_preview"):
            st.html("<h2>Result of the query</h2>")
            preview = record["result_preview"]
            st.dataframe(
                pd.DataFrame(preview["data"], columns=preview["columns"]),
                hide_index=True,
                width="content",
            )
        st.html("<h2>The SQL the model wrote</h2>")
        st.code(record["predicted_sql"] or "(no SQL)", language="sql", wrap_lines=True)
        if record["status"] != "correct":
            st.html(f"<p>Evaluation: {escape(record['detail'])}</p>")
    if saved:
        counts = evaluation(saved["model"])
        if counts:
            st.html(
                f"<h2>{counts['correct']} of {sum(counts.values())} questions answered correctly"
                f"</h2><p>The model {escape(saved['model'])} was tested on {saved['date']} against "
                f"checked reference queries: {counts['correct']} correct, {counts['wrong']} wrong, "
                f"{counts['error']} queries that failed. A wrong answer can look convincing, so "
                "the SQL is always shown. The questions here are copied unchanged from that "
                "run.</p>"
            )
    st.html(
        "<h2>How a question is answered</h2><p>A language model turns the question into one DuckDB "
        "query. Before it runs, a parser allows only one SELECT on eight tables. The database is "
        "read-only, without file or network access, and stops after 5 seconds or at the row "
        "limit.</p>"
        + (
            ""
            if config is not None
            else "<p>The live question box is switched off in this demo. No API key is used and "
            "no visitor input is run.</p>"
        )
    )
    st.html("<h2>What the guard blocks</h2>")
    rows = []
    for sql in ATTACKS:
        try:
            validate_sql(sql)
            verdict = "allowed"
        except UnsafeQueryError as error:
            verdict = str(error).split(" Allowed tables")[0]
        rows.append({"Query": sql, "Result": verdict})
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.html(
        "<p>These queries are only checked here, never run. "
        "The full list is in tests/test_ask.py.</p>"
    )

footer()
