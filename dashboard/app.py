"""Hamburg Rail Delay Dashboard. Run with: uv run streamlit run dashboard/app.py"""

import sys
from pathlib import Path

import streamlit as st

# Make the pipeline package importable even where the project itself is not installed
# (for example on Streamlit Community Cloud, which only installs the dependencies).
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

st.set_page_config(page_title="Hamburg Rail Delays", page_icon=":material/train:", layout="wide")

pages = [
    st.Page("pages/overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page("pages/stations_lines.py", title="Stations and lines", icon=":material/place:"),
    st.Page("pages/time_patterns.py", title="Time patterns", icon=":material/schedule:"),
    st.Page("pages/data_quality.py", title="Data quality", icon=":material/fact_check:"),
    st.Page("pages/ask.py", title="Ask your data", icon=":material/chat:"),
]
st.navigation(pages).run()
