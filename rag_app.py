"""Run from the repository root with: python -m streamlit run rag_app.py."""
import os
from html import escape
from time import perf_counter
from urllib.error import URLError

import streamlit as st

from researchpilot.paper_retrieval import ABSTRACT_THRESHOLD, K1, K2, PAPER_MODES, PaperRetriever
from researchpilot.rag import ROOT, CITATION, Generator, Retriever

st.set_page_config(page_title="ResearchPilot")
st.title("ResearchPilot")


@st.cache_resource
def load_retriever():
    return Retriever()


@st.cache_resource
def load_paper_retriever(index_root, k1, k2, threshold):
    return PaperRetriever(index_root, k1, k2, threshold)


with st.form("research"):
    question = st.text_area("Research question")
    paper_id = st.text_input("ACL Anthology ID (optional)")
    modes = {
        "traditional": "Traditional RAG · full-text retrieval",
        "adaptive": "Adaptive RAG · abstract-first retrieval",
        "adaptive-hybrid": "Adaptive Hybrid RAG · keyword and semantic search",
        "fulltext": "Baseline · cached full text and abstracts",
        "abstract": "Baseline · abstracts only",
    }
    mode = st.selectbox("Retrieval mode", list(modes), index=3, format_func=modes.get)
    compare = st.checkbox("Prioritize evidence from multiple papers")
    submitted = st.form_submit_button("Find evidence and answer")

if submitted and question.strip():
    st.session_state.pop("research_result", None)
    try:
        with st.spinner("Retrieving papers and generating an answer…"):
            question_text = question.strip()
            selected_paper = paper_id.strip() or None
            if mode in PAPER_MODES:
                retriever = load_paper_retriever(
                    os.getenv("RAG_INDEX_ROOT", str(ROOT / "data" / "vectordb")),
                    int(os.getenv("RAG_K1", str(K1))), int(os.getenv("RAG_K2", str(K2))),
                    float(os.getenv("RAG_ABSTRACT_THRESHOLD", str(ABSTRACT_THRESHOLD))),
                )
                candidates, trace = retriever.retrieve(question_text, mode, selected_paper, compare)
            else:
                candidates = load_retriever().retrieve(question_text, mode, selected_paper, compare)
                trace = None
            started = perf_counter()
            result = Generator().answer(question_text, candidates)
            if trace:
                trace["timing_seconds"]["generation_with_packing"] = perf_counter() - started
                result["retrieval"] = trace
    except (OSError, ValueError, RuntimeError, KeyError, URLError) as exc:
        st.error(str(exc))
    else:
        st.session_state["research_result"] = result

if result := st.session_state.get("research_result"):
    answer = CITATION.sub(lambda match: f'<a href="#source-{match[1]}">{match[0]}</a>',
                          escape(result["answer"])).replace("\n", "<br>")
    st.markdown(answer, unsafe_allow_html=True)
    for evidence_id, source in result["sources"].items():
        st.header(f"[{evidence_id}] {source['title']}", anchor=f"source-{evidence_id}")
        st.caption(source["section"])
        st.text(source["text"])
        st.link_button("ACL Anthology paper", source["paper_url"])
        if source["text_url"]:
            st.link_button("arXiv source version", source["text_url"])

    if trace := result.get("retrieval"):
        with st.expander("Retrieval details"):
            st.json(trace)
            st.caption(f"Evidence tokens: {result['evidence_tokens']}")
