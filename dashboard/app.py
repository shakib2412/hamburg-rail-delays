"""Hamburg Rail Delay Dashboard. Run with: uv run streamlit run dashboard/app.py"""

import streamlit as st

st.set_page_config(page_title="Hamburg Rail Delays", page_icon=":material/train:", layout="wide")

pages = [
    st.Page("pages/overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page("pages/stations_lines.py", title="Stations and lines", icon=":material/place:"),
    st.Page("pages/time_patterns.py", title="Time patterns", icon=":material/schedule:"),
    st.Page("pages/data_quality.py", title="Data quality", icon=":material/fact_check:"),
    st.Page("pages/ask.py", title="Ask your data", icon=":material/chat:"),
]
st.navigation(pages).run()
