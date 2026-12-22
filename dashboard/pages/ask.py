"""Ask your data: plain-English questions turned into SQL by an LLM.

The public demo never calls an LLM and runs no visitor input. It shows saved, real results of
the evaluation run. The live question box appears only where LLM_BASE_URL and LLM_MODEL are
set, for example on your own machine with Ollama.
"""

import json

import pandas as pd
import streamlit as st

from hamburg_rail import ask
from hamburg_rail.sql_guard import UnsafeQueryError, validate_sql

from common import AGG_DIR, footer

EXAMPLES_FILE = AGG_DIR / "ask_examples.json"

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

st.title("Ask your data")
st.markdown(
    "A language model turns a question into one DuckDB query on the marts. The app shows the "
    "SQL, the result and a short answer. Every query passes three checks before it runs: "
    "a parser that allows one `SELECT` on eight tables, a read-only database without file or "
    "network access, and a row limit with a 5-second timeout."
)


@st.cache_resource
def connection():
    return ask.default_connection(AGG_DIR)


config = ask.config_from_env()
if config is not None:
    st.subheader("Ask a question")
    st.caption(f"Model: `{config.model}`. Answers can be wrong; check the SQL.")
    with st.form("ask"):
        question = st.text_input(
            "Question", placeholder="Which station had the most cancellations?"
        )
        submitted = st.form_submit_button("Ask")
    if submitted and question.strip():
        with st.spinner("Writing and running the query..."):
            try:
                result = ask.ask(config, connection(), question.strip())
            except ConnectionError as error:
                st.error(str(error))
                st.stop()
        st.code(result.sql, language="sql")
        if result.error:
            st.warning(f"The query was not run: {result.error}")
        else:
            st.dataframe(result.result.data, hide_index=True)
            if result.result.truncated:
                st.caption(f"Only the first {ask.MAX_ROWS:,} rows are shown.")
            st.markdown(result.answer)
else:
    saved_note = (
        "Below are saved results from a real evaluation run."
        if EXAMPLES_FILE.exists()
        else "The evaluation has not been run yet, so there are no saved results to show."
    )
    st.info(
        "The live question box is switched off in this demo, so no API key is used and no "
        f"visitor input is run. {saved_note}"
    )

st.subheader("Saved examples")
if EXAMPLES_FILE.exists():
    saved = json.loads(EXAMPLES_FILE.read_text(encoding="utf-8"))
    st.caption(f"Model `{saved['model']}`, run on {saved['date']}. Copied unchanged.")
    for item in saved["examples"]:
        label = {"correct": "correct", "wrong": "wrong answer"}.get(item["status"], item["status"])
        with st.expander(f"{item['question']} ({label})"):
            st.code(item["predicted_sql"] or "(no SQL)", language="sql")
            if item.get("result_preview"):
                preview = item["result_preview"]
                st.dataframe(
                    pd.DataFrame(preview["data"], columns=preview["columns"]), hide_index=True
                )
            if item.get("answer"):
                st.markdown(item["answer"])
            if item["status"] != "correct":
                st.caption(f"Evaluation: {item['detail']}")
else:
    st.caption("No saved examples yet. They are written by `uv run hamburg-rail evaluate`.")

st.subheader("What the guard blocks")
rows = []
for sql in ATTACKS:
    try:
        validate_sql(sql)
        verdict = "allowed"
    except UnsafeQueryError as error:
        verdict = str(error).split(" Allowed tables")[0]
    rows.append({"Query": sql, "Result": verdict})
st.dataframe(pd.DataFrame(rows), hide_index=True)
st.caption("These queries are only checked here, never run. The full list is in tests/test_ask.py.")

footer()
