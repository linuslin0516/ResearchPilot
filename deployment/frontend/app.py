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
from process_view import candidate_rows, render_process

st.set_page_config(page_title="ResearchPilot", layout="wide")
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
    st.session_state.pop("inspect_recalled_chunk", None)
    request_started = perf_counter()
    progress = st.status("Loading retrieval resources…", expanded=True)
    draft = st.empty()
    streamed_parts = []
    last_rendered = [0.0]
    def on_token(text):
        streamed_parts.append(text)
        now = perf_counter()
        if now - last_rendered[0] >= 0.05:
            draft.markdown(escape("".join(streamed_parts)).replace("\n", "<br>"), unsafe_allow_html=True)
            last_rendered[0] = now
    def on_stage(stage, data):
        if stage == "retrieving":
            progress.update(label="1 / 4 · Recalling candidate chunks…", expanded=True)
        elif stage == "recalled":
            progress.update(label=f"2 / 4 · Reranking {len(data['candidate_details'])} chunks…", expanded=True)
            with progress:
                st.write("First-round candidates (before reranking)")
                st.dataframe([{k: v for k, v in row.items() if k not in
                               ("Reranker score", "Score rank", "Selection order")}
                              for row in candidate_rows(data)], hide_index=True, key="recall_live")
        elif stage == "retrieved":
            progress.update(label="3 / 4 · Packing selected evidence…", expanded=True)
            with progress:
                st.write("Reranking completed; selection order includes Group A coverage priorities.")
                st.dataframe(candidate_rows(data), hide_index=True, key="rerank_live")
        elif stage == "packed":
            progress.update(label=f"4 / 4 · Streaming answer from {len(data['prompt_evidence'])} evidence blocks…", expanded=True)
            with progress:
                st.write(f"{data['evidence_tokens']} evidence tokens sent to Qwen. "
                         "The answer below is provisional until generation and citation checks finish.")
    try:
        retriever, lock = resources(abstract_dense)
        progress.update(label="Waiting for the inference slot…")
        with lock:
            result = answer(question, retriever, paper_id=paper_id.strip() or None,
                            on_token=on_token, on_stage=on_stage)
            result.update(page_response_seconds=perf_counter() - request_started, question=question)
            st.session_state.result = result
        draft.empty()
        progress.update(label="Complete · Answer and citation IDs checked", state="complete", expanded=False)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        draft.empty()
        progress.update(label="Request failed · Partial answer discarded", state="error", expanded=False)
        st.error(str(exc))

if result := st.session_state.get("result"):
    timing = result["retrieval"]["timing_seconds"]
    st.caption(f"Response time: {result.get('page_response_seconds', timing['total']):.2f} s "
               f"(includes initialization/wait) · Retrieval: {timing['retrieval']:.2f} s · "
               f"Generation + evidence packing: {timing['generation_with_packing']:.2f} s · "
               f"Evidence: {result['evidence_tokens']} / 4096 tokens")
    rendered = CITATION.sub(lambda m: f'<a href="#source-{m[1]}">{m[0]}</a>', escape(result["answer"]))
    st.markdown(rendered.replace("\n", "<br>"), unsafe_allow_html=True)
    with st.expander("Explore the RAG process", expanded=False):
        render_process(result)
    for key, source in result["sources"].items():
        st.header(f"[{key}] {source['title']}", anchor=f"source-{key}")
        st.caption(" · ".join(str(x) for x in [source.get("section"),
                    ", ".join(source.get("authors", [])), source.get("publication_date"), source.get("chunk_id")] if x))
        st.text(source["text"])
        st.link_button("Open paper", source["paper_url"], key=key)
