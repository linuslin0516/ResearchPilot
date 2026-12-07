"""Display observed retrieval decisions, not a simulated pipeline or model reasoning."""
import json
import streamlit as st


def candidate_rows(trace):
    return [{"Recall order": c["recall_order"], "Paper": c["title"],
             "Paper ID": c["paper_id"], "Chunk": c["chunk_id"],
             "Recall routes": ", ".join(c["routes"]), "RRF score": c["fusion_score"],
             "Reranker score": c.get("reranker_score"), "Score rank": c.get("score_rank"),
             "Selection order": c.get("selection_order")}
            for c in trace.get("candidate_details", [])]


def render_process(result):
    trace = result["retrieval"]
    details = trace.get("candidate_details", [])
    if not details:
        st.info("Detailed retrieval history is unavailable for this earlier response. Submit a new question.")
        return
    prompt = result.get("prompt_evidence", {})
    selected = [c for c in details if c.get("selection_order") is not None]
    st.markdown(f"**{len(details)} recalled chunks → {len(selected)} selected chunks → "
                f"{len(prompt)} prompt evidence blocks → {len(result['sources'])} cited blocks**")
    st.caption("These are the actual records for this response. Chunk counts may be below the configured limits.")
    recall, rerank, packing = st.tabs(["1 · Recall", "2 · Rerank", "3 · Evidence sent to Qwen"])
    with recall:
        st.write("Body semantic search and title/abstract BM25 provide the initial candidates. "
                 "Group A also searches literal question fragments within relevant papers and across the corpus. "
                 "Reciprocal Rank Fusion combines route ranks; coverage rules choose up to 48 chunks.")
        st.caption("Recall order includes coverage priorities, so it is not a pure RRF-score ranking. "
                   "Equivalent text within the same title may be merged.")
        st.write("Question fragments:", trace.get("requirements", []))
        if trace.get("resolved_entities"):
            st.write("Matched paper names:", [e["title"] for e in trace["resolved_entities"]])
        rows = candidate_rows(trace)
        st.dataframe([{k: v for k, v in row.items() if k not in
                       ("Reranker score", "Score rank", "Selection order")} for row in rows],
                     hide_index=True, key="recall_final")
        index = st.selectbox("Inspect a recalled chunk", range(len(details)),
                             format_func=lambda i: f"{i + 1}. {details[i]['title']} · {details[i]['chunk_id']}",
                             key="inspect_recalled_chunk")
        source = details[index]
        st.caption(f"Paper ID: {source['paper_id']} · Section: {source['section']}")
        st.text(source["text"])
        st.link_button("Open this paper", source["paper_url"], key="inspect_paper")
        st.caption("The reranker evaluated this question text against the chunk's title, section and body:")
        st.text(source["reranker_query"])
    with rerank:
        st.write("BAAI/bge-reranker-base scores each query–chunk pair (maximum pair length: 512 tokens). "
                 "Only the recalled chunks are scored. Group A then keeps up to 24, preserving supported "
                 "question-fragment and matched-paper coverage before filling by score.")
        st.caption("Score rank and selection order can differ. Scores are relevance estimates, "
                   "not probabilities that a claim is true. An empty selection order means the chunk was dropped.")
        st.dataframe(sorted(rows, key=lambda row: row["Score rank"]), hide_index=True, key="rerank_final",
                     column_order=["Score rank", "Selection order", "Reranker score", "Recall order",
                                   "Chunk", "Paper", "Paper ID", "Recall routes", "RRF score"],
                     column_config={"Reranker score": st.column_config.NumberColumn(format="%.4f"),
                                    "Paper": st.column_config.TextColumn(width="medium")})
    with packing:
        st.write("Selected chunks are packed in selection order under a 4,096-token evidence budget. "
                 "Duplicate or oversized blocks can be skipped. The complete prompt must also fit "
                 "8,192 tokens with 1,024 tokens reserved for the answer and a 128-token margin.")
        st.caption(f"Evidence: {result['evidence_tokens']} / 4096 tokens · "
                   f"Complete prompt: {result.get('prompt_tokens', 'not sent')} tokens")
        st.dataframe([{"Paper": p["title"], "Chunk": p.get("chunk_id"),
                       "Decision": p["status"],
                       "Evidence ID": p.get("evidence_id", ""),
                       "Cited in answer": p.get("evidence_id") in result["sources"]}
                      for p in result.get("packing", [])], hide_index=True, key="packing_final",
                     column_order=["Evidence ID", "Decision", "Cited in answer", "Chunk", "Paper"],
                     column_config={"Paper": st.column_config.TextColumn(width="medium")})
        for key, source in prompt.items():
            with st.expander(f"[{key}] {source['title']} · {source.get('chunk_id', '')}"):
                st.caption("Cited in answer" if key in result["sources"] else "Sent to Qwen; not cited in answer")
                st.text(source["text"])
    export = {"question": result.get("question"), "answer": result["answer"],
              "candidates": details, "requirements": trace.get("requirements"),
              "recall_routes": trace.get("recall_routes"), "timing_seconds": trace["timing_seconds"],
              "packing": result.get("packing"), "prompt_evidence": prompt,
              "cited_sources": result["sources"], "generation": result.get("generation"),
              "evidence_tokens": result["evidence_tokens"], "prompt_tokens": result.get("prompt_tokens")}
    st.download_button("Download this RAG trace (JSON)", json.dumps(export, ensure_ascii=False, indent=2),
                       file_name="researchpilot-rag-trace.json", mime="application/json")
    st.caption("Citation IDs are checked against the sent evidence. This does not automatically verify "
               "that every claim is supported by its source.")
