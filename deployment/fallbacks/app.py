"""Browser interface invoking the Traditional 48 CLI unchanged."""
import json
from pathlib import Path
import subprocess
import sys
from threading import Lock
from time import perf_counter

import streamlit as st

st.set_page_config(page_title="ResearchPilot", page_icon="📚")
st.title("ResearchPilot")
st.caption("Search NLP papers and get an answer with evidence citations.")


@st.cache_resource
def query_lock():
    return Lock()


with st.form("question"):
    question = st.text_area("Research question", max_chars=6000)
    paper_id = st.text_input("Paper ID (optional)", max_chars=200)
    submitted = st.form_submit_button("Find evidence and answer")

if submitted:
    st.session_state.pop("answer", None)
    if not question.strip():
        st.warning("Enter a research question.")
    else:
        command = [sys.executable, str(Path(__file__).with_name("traditional_48_rag.py")),
                   question.strip(), "--dataset", "data-v2"]
        if paper_id.strip():
            command.extend(["--paper-id", paper_id.strip()])
        try:
            started = perf_counter()
            with st.spinner("Retrieving evidence and answering…"):
                with query_lock():
                    process = subprocess.run(command, capture_output=True, text=True, timeout=600)
                if process.returncode:
                    raise RuntimeError("The query could not finish. Please try again with a narrower question.")
                st.session_state.answer = json.loads(process.stdout)
                st.session_state.elapsed = perf_counter() - started
        except (RuntimeError, ValueError, subprocess.TimeoutExpired, OSError) as exc:
            st.error(str(exc))

if result := st.session_state.get("answer"):
    st.caption(f"Response time: {st.session_state.elapsed:.1f} seconds")
    st.markdown(result["answer"])
    for key, source in result["sources"].items():
        with st.expander(f"[{key}] {source['title']}", expanded=True):
            st.caption(source.get("section") or "Evidence")
            st.text(source["text"])
            st.link_button("Open paper", source["paper_url"])
