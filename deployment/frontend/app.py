"""Streamlit UI for the Group A deployment only."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from threading import Lock
from html import escape
import streamlit as st
from researchpilot.rag import CITATION
from researchpilot.service import build_retriever, answer

st.set_page_config(page_title="ResearchPilot")
st.title("ResearchPilot")

@st.cache_resource
def resources(abstract_dense):
    return build_retriever(abstract_dense=abstract_dense), Lock()

with st.form("research"):
    question = st.text_area("Research question")
    paper_id = st.text_input("Paper ID (optional)")
    abstract_dense = st.checkbox("Include abstract semantic search", value=False)
    submitted = st.form_submit_button("Find evidence and answer")

if submitted:
    st.session_state.pop("result", None)
    try:
        with st.spinner("Retrieving evidence and answering…"):
            retriever, lock = resources(abstract_dense)
            with lock:
                st.session_state.result = answer(question, retriever, paper_id=paper_id.strip() or None)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        st.error(str(exc))

if result := st.session_state.get("result"):
    rendered = CITATION.sub(lambda m: f'<a href="#source-{m[1]}">{m[0]}</a>', escape(result["answer"]))
    st.markdown(rendered.replace("\n", "<br>"), unsafe_allow_html=True)
    for key, source in result["sources"].items():
        st.header(f"[{key}] {source['title']}", anchor=f"source-{key}")
        st.caption(" · ".join(str(x) for x in [source.get("section"),
                    ", ".join(source.get("authors", [])), source.get("publication_date"), source.get("chunk_id")] if x))
        st.text(source["text"])
        st.link_button("Open paper", source["paper_url"], key=key)
