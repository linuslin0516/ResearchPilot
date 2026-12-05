"""Streamlit UI for the Group A deployment only."""
import sys
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from threading import Lock
from time import perf_counter
from html import escape
import streamlit as st
from researchpilot.rag import CITATION
from researchpilot.service import build_retriever, answer

st.set_page_config(page_title="ResearchPilot")
st.title("ResearchPilot")

demo_questions = json.loads(Path(__file__).with_name("demo_questions.json").read_text(encoding="utf-8"))
demo_by_label = {item["label"]: item["question"] for item in demo_questions}

def choose_demo():
    selected = st.session_state.demo_question
    if selected in demo_by_label:
        st.session_state.question = demo_by_label[selected]
        st.session_state.paper_id = ""
        st.session_state.pop("result", None)

st.selectbox("Example questions", ["Choose an example…", *demo_by_label],
             key="demo_question", on_change=choose_demo)
st.caption("Choose an example to fill the question, then click Find evidence and answer.")

@st.cache_resource
def resources(abstract_dense):
    return build_retriever(abstract_dense=abstract_dense), Lock()

with st.form("research"):
    question = st.text_area("Research question", key="question")
    paper_id = st.text_input("Paper ID (optional)", key="paper_id")
    abstract_dense = st.checkbox("Include abstract semantic search", value=False)
    submitted = st.form_submit_button("Find evidence and answer")

if submitted:
    st.session_state.pop("result", None)
    request_started = perf_counter()
    try:
        with st.spinner("Retrieving evidence and answering…"):
            retriever, lock = resources(abstract_dense)
            with lock:
                st.session_state.result = answer(question, retriever, paper_id=paper_id.strip() or None)
                st.session_state.result["page_response_seconds"] = perf_counter() - request_started
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        st.error(str(exc))

if result := st.session_state.get("result"):
    timing = result["retrieval"]["timing_seconds"]
    st.caption(f"Response time: {result.get('page_response_seconds', timing['total']):.2f} s "
               f"(includes initialization/wait) · Retrieval: {timing['retrieval']:.2f} s · "
               f"Generation + evidence packing: {timing['generation_with_packing']:.2f} s · "
               f"Evidence: {result['evidence_tokens']} / 4096 tokens")
    rendered = CITATION.sub(lambda m: f'<a href="#source-{m[1]}">{m[0]}</a>', escape(result["answer"]))
    st.markdown(rendered.replace("\n", "<br>"), unsafe_allow_html=True)
    for key, source in result["sources"].items():
        st.header(f"[{key}] {source['title']}", anchor=f"source-{key}")
        st.caption(" · ".join(str(x) for x in [source.get("section"),
                    ", ".join(source.get("authors", [])), source.get("publication_date"), source.get("chunk_id")] if x))
        st.text(source["text"])
        st.link_button("Open paper", source["paper_url"], key=key)
