"""Run from the repository root with: python -m streamlit run rag_app.py."""
import os
from html import escape
from time import perf_counter
from urllib.error import URLError

import streamlit as st

from researchpilot.paper_retrieval import ABSTRACT_THRESHOLD, DATASETS, K1, K2, PAPER_MODES, PaperRetriever
from researchpilot.rag import ROOT, CITATION, Generator, Retriever

st.set_page_config(page_title="ResearchPilot")
st.title("ResearchPilot")


@st.cache_resource
def load_retriever():
    return Retriever()


@st.cache_resource
def load_paper_retriever(index_root, k1, k2, threshold, dataset, abstract_dense, fulltext_directory):
    return PaperRetriever(index_root, k1, k2, threshold, dataset=dataset,
                          abstract_dense=abstract_dense, fulltext_directory=fulltext_directory)


with st.form("research"):
    question = st.text_area("Research question")
    paper_id = st.text_input("Paper ID (optional)", help="ACL Anthology, arXiv, or s2:<corpusid> for data-v2")
    modes = {
        "traditional": "Traditional RAG · hybrid search",
        "adaptive-v2": "Adaptive RAG V2 · hybrid search and answer checks",
        "traditional-v1": "Legacy Traditional · dense-only retrieval",
        "adaptive": "Legacy Adaptive · abstract-first retrieval",
        "adaptive-hybrid": "Legacy Adaptive Hybrid · abstract-first fusion",
        "fulltext": "Baseline · cached full text and abstracts",
        "abstract": "Baseline · abstracts only",
    }
    mode = st.selectbox("Retrieval mode", list(modes), index=0, format_func=modes.get)
    dataset = st.selectbox(
        "Corpus for Traditional and Adaptive modes", list(DATASETS),
        index=int(os.getenv("RAG_DATASET") == "data-v2"),
        format_func={"data-v1": "data-v1 · legacy cache", "data-v2": "data-v2 · configured full-text index"}.get,
    )
    abstract_dense = st.checkbox("Include abstract semantic search", value=False,
                                help="Optional for Traditional and Adaptive V2. Keyword search still uses titles and abstracts.")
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
                    int(os.getenv("RAG_K1", str(K1))), int(os.getenv("RAG_K2", "10")),
                    float(os.getenv("RAG_ABSTRACT_THRESHOLD", str(ABSTRACT_THRESHOLD))), dataset,
                    abstract_dense, os.getenv("RAG_FULLTEXT_DIRECTORY") or None,
                )
                if mode == "adaptive-v2":
                    from researchpilot.adaptive_v2 import AdaptivePipeline
                    result = AdaptivePipeline(retriever, Generator()).run(question_text, selected_paper)
                    trace = result["retrieval"]
                else:
                    candidates, trace = retriever.retrieve(question_text, mode, selected_paper, compare)
            else:
                candidates = load_retriever().retrieve(question_text, mode, selected_paper, compare)
                trace = None
            started = perf_counter()
            if mode != "adaptive-v2":
                result = Generator().answer(question_text, candidates, evidence_budget=4096)
            if trace and mode != "adaptive-v2":
                trace["timing_seconds"]["generation_with_packing"] = perf_counter() - started
                result["retrieval"] = trace
    except (OSError, ValueError, RuntimeError, KeyError, URLError) as exc:
        st.error(str(exc))
    else:
        st.session_state["research_result"] = result

if result := st.session_state.get("research_result"):
    if result.get("status") in ("unverified", "incomplete", "partial_or_insufficient"):
        st.info("Some parts may be incomplete or unverified. Check the cited evidence.")
    answer = CITATION.sub(lambda match: f'<a href="#source-{match[1]}">{match[0]}</a>',
                          escape(result["answer"])).replace("\n", "<br>")
    st.markdown(answer, unsafe_allow_html=True)
    for evidence_id, source in result["sources"].items():
        st.header(f"[{evidence_id}] {source['title']}", anchor=f"source-{evidence_id}")
        authors = ", ".join(source.get("authors", []))
        details = [source["section"], authors, source.get("publication_date"), source.get("chunk_id")]
        st.caption(" · ".join(value for value in details if value))
        st.text(source["text"])
        st.link_button("Open paper", source["paper_url"], key=f"paper-{evidence_id}")
        if source["text_url"]:
            st.link_button("Open indexed source", source["text_url"], key=f"source-{evidence_id}")

    if trace := result.get("retrieval"):
        with st.expander("Retrieval details"):
            st.json(trace)
            st.caption(f"Evidence tokens: {result['evidence_tokens']}")
