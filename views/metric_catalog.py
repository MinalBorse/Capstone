"""
views/metric_catalog.py - the "Metric catalog" page: browse and search the catalog.

Not to be confused with app/catalog.py, the search ENGINE this page uses.

THE CONCEPTS USED HERE
    Knowledge base     -> data/metric_catalog.md, shown to PEOPLE here
    Shared definitions -> the AI's search_catalog tool uses the SAME engine and
                          file, so managers and the AI agree on every definition

The same catalog the AI searches with its search_catalog tool (agentic RAG).
Showing it to users too means everyone works with the SAME definitions.
"""

import streamlit as st

from app import catalog
from app.ui.components import page_header

page_header(
    "Metric catalog",
    "The official definitions behind every number. "
    "The AI searches this catalog when it needs a definition.",
    eyebrow="Learn",
)

entries, _ = catalog.load_catalog()
if not entries:
    st.warning("The catalog file data/metric_catalog.md was not found.", icon=":material/error:")
    st.stop()

query = st.text_input(
    "Search the catalog", placeholder="For example: discount policy, active customer, AOV"
)

if query:
    # The SAME search the AI uses, so users see what the AI would find.
    results = catalog.search(query, limit=5)
    if not results:
        st.info("No entry matches those words. Try the metric's full name.")
    for entry, score in results:
        with st.container(border=True):
            st.markdown(f"**{entry.title}**")
            st.markdown(entry.text)
            st.caption(f"Match score: {score}")
else:
    st.caption(f"{len(entries)} entries")
    for entry in entries:
        with st.expander(entry.title):
            st.markdown(entry.text)
