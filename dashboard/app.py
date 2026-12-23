"""Hamburg Rail Delay Dashboard. Run with: uv run streamlit run dashboard/app.py"""

import sys
from pathlib import Path

import streamlit as st

# Make the pipeline package importable even where the project itself is not installed
# (for example on Streamlit Community Cloud, which only installs the dependencies).
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

st.set_page_config(page_title="Hamburg rail delays", page_icon=":material/train:", layout="wide")
st.html(Path(__file__).with_name("style.css"))

# The folder is not called "pages": Streamlit would then open a direct link to a page without
# this file, so without the style and the navigation, as long as nobody has opened the start page.
pages = [
    st.Page("views/overview.py", title="Overview", default=True),
    st.Page("views/stations_lines.py", title="Stations and lines"),
    st.Page("views/time_patterns.py", title="Times"),
    st.Page("views/data_quality.py", title="Data quality"),
    st.Page("views/ask.py", title="Ask"),
]
current = st.navigation(pages, position="hidden")
with st.container(key="nav", horizontal=True, wrap=False):
    st.html("<b>Hamburg rail delays</b>", width="content")
    for i, page in enumerate(pages):
        # The key of the open page's container carries the red line in style.css.
        with st.container(key="nav_open" if page == current else f"nav_{i}", width="content"):
            st.page_link(page)
current.run()
