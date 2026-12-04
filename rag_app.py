"""Run from the repository root with: python -m streamlit run rag_app.py."""
from html import escape
from urllib.error import URLError

import streamlit as st

from researchpilot.rag import CITATION, Generator, Retriever

st.set_page_config(page_title="ResearchPilot")
st.title("ResearchPilot")


@st.cache_resource
def load_retriever():
    return Retriever()


with st.form("research"):
    question = st.text_area("Research question")
    paper_id = st.text_input("ACL Anthology ID (optional)")
    mode = st.selectbox("Evidence", ["fulltext", "abstract"],
                        format_func={"fulltext": "Cached full text and abstracts",
                                     "abstract": "Abstracts only"}.get)
    compare = st.checkbox("Prioritize evidence from multiple papers")
    submitted = st.form_submit_button("Find evidence and answer")

if submitted and question.strip():
    st.session_state.pop("research_result", None)
    try:
        with st.spinner("Retrieving papers and generating an answer…"):
            candidates = load_retriever().retrieve(question.strip(), mode, paper_id.strip() or None, compare)
            result = Generator().answer(question.strip(), candidates)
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
