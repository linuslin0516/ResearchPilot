[English](RAG_ARCHITECTURE.en.md) | [简体中文](RAG_ARCHITECTURE.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# ResearchPilot RAG: Historical V1 Architecture and Implementation

[中文版](RAG_ARCHITECTURE.zh-CN.md)

> December 5, 2026: this branch changes Traditional to mandatory body dense + BM25 recall and adds Adaptive V2. Abstract dense defaults off and is user-selectable. See the [current architecture and implementation](RAG_V2_DESIGN.en.md). The remainder of this page is historical V1 documentation; its Traditional diagram now corresponds to `traditional-v1`, not the current `traditional` entry point.

The first release runs two-stage vector retrieval on the RTX 3080 host. It finds papers in ACL Anthology, then retrieves passages from the existing full-text index. A self-hosted Qwen model answers from the selected evidence. Users can click a citation to see the exact text supplied to the model.

> The 10,679-paper data-v2 192 corpus is supported by all three comparison modes. Select **data-v2** in the app or pass `--dataset data-v2` to the scripts. See the [data-v2 setup](PROJECT_HISTORY.md#select-the-data-v2-corpus). The original baseline remains on data-v1.

## Target architecture for the 10,000-paper comparison

All three pipelines use a fixed corpus of approximately 10,000 papers with full text. The abstract index stores one vector per available abstract. The full-text index stores one vector per passage. Both use the same `paper_id`. Before evaluation, freeze the data snapshot and record the number of full-text papers, abstract coverage, and passage count. The current demo uses the broader 136,547-entry paper index. The controlled experiment restricts abstract retrieval to the 10,000-paper corpus.

**K1** is the maximum number of unique papers sent to the paper reranker. **K2** is the maximum number of papers retained after reranking. For Adaptive RAG, the abstract candidates and full-text additions together can contribute at most K1 papers. Passage counts use separate limits.

### Traditional RAG with full-text retrieval

```mermaid
flowchart TD
    Q["User question"] --> V["Encode query with BGE"]
    V --> F["Search the full-text FAISS index for the fixed corpus"]
    F --> G["Group by paper ID and score each paper by its best passage"]
    G --> P["Keep up to K1 candidate papers"]
    P --> R["Apply the shared paper reranker and retain K2 papers"]
    R --> C["Select evidence from those papers within the token budget"]
    C --> A["Generate with Qwen and show clickable citations"]
```

Retrieve passages by vector similarity, group them by `paper_id`, and rank papers by the highest passage score. Expand the passage search if the results are concentrated in too few papers. This pipeline uses the full-text index throughout.

### Adaptive RAG with abstract-first candidate retrieval

```mermaid
flowchart TD
    Q["User question"] --> V["Encode query with BGE"]
    V --> S["Retrieve up to K1 papers from the abstract index"]
    S --> T["Filter using a relevance threshold calibrated on the validation set"]
    T --> D{"Did K1 papers pass the filter?"}
    D -- "Yes" --> P["Use the abstract candidates"]
    D -- "No, including zero" --> F["Search full-text passages, group by paper, exclude papers already selected"]
    F --> M["Fill the remaining slots up to K1"]
    P --> R["Apply the shared paper reranker and retain K2 papers"]
    M --> R
    R --> C["Select evidence from those papers within the same token budget"]
    C --> A["Generate with Qwen and show clickable citations"]
```

If K1 is 20 and 12 abstract candidates pass, add up to 8 distinct papers from full-text retrieval. If none pass, use the traditional pipeline's full-text candidate retrieval. If fewer than K1 candidates are available across both indexes, rerank the candidates found. When abstracts fill all K1 slots, the pipeline skips the corpus-wide full-text search. It still retrieves passages within candidate papers for shared reranking and final evidence selection.

### Adaptive Hybrid RAG with keyword and semantic abstract ranking

```mermaid
flowchart TD
    Q["User question"] --> D["Search abstracts with BGE and FAISS"]
    Q --> B["Search titles and abstracts in the same corpus with BM25"]
    D --> F["Filter low similarity and fuse ranked lists with RRF"]
    B --> F
    F --> P["Retain up to K1 distinct papers"]
    P --> A{"Are K1 papers available?"}
    A -- "No" --> C["Backfill from full-text vectors and deduplicate by paper ID"]
    A -- "Yes" --> R["Apply the shared reranker and retain K2"]
    C --> R
    R --> E["Select full-text evidence, generate with Qwen, and show citations"]
```

BM25 searches titles and abstracts in the same paper set. Query tokenization removes common English stop words and preserves hyphenated and dotted terms. The semantic list uses the existing Adaptive similarity threshold. The keyword list requires a positive BM25 score. Each list retrieves up to 100 candidates by default, with depth increasing to K1 if K1 exceeds 100. Equal-weight **reciprocal rank fusion (RRF)** assigns each rank a contribution of `1 / (60 + rank)`, starting at rank 1. A paper can qualify through either list, with contributions summed when both lists contain it. Full-text backfill, reranking, and generation reuse the Adaptive pipeline. The retrieval trace records both input rankings and the fused selection.

Run `python scripts/adaptive_hybrid_rag.py "Your question" --k1 20 --k2 10`. Use the same K1, K2, and evidence budget for Traditional, Adaptive, and Adaptive Hybrid. The Adaptive–Hybrid comparison isolates the first-stage candidate ranking. Alongside answer quality, citation support, and latency, record whether keyword retrieval finds papers missed by semantic retrieval and whether weak lexical matches fill candidate slots. Recall quality requires empirical validation.

### Suggested parameters

| Parameter | Starting value | Rationale and validation |
| --- | --- | --- |
| **K1, papers before reranking** | **20** | Existing LitSearch Recall@20 is 0.665 and Recall@5 is 0.507. Use those results to set a starting point, then compare 10, 20, and 40 on the fixed corpus's validation set. |
| **K2, papers after reranking** | **5** | Preserve room for multiple sources while limiting full-text work. Compare 3, 5, and 8 on paper recall, evidence coverage, and latency. |
| Corpus-wide full-text retrieval depth | **Start at 100 passages** | Group by paper and exclude abstract candidates before filling the available slots. If too few distinct papers remain, try 200, then a provisional cap of 400. These depths require validation. |
| Abstract relevance threshold | **Calibrate on the validation set** | Track accepted abstracts, full-text fallback rate, and paper recall. Choose the threshold using labeled candidates and missed papers, then freeze it before testing. |
| Shared paper reranker | **Start with a cross-encoder** | Give both pipelines the same model and input format: query, paper title, and highest-similarity full-text passage, with the same passage length cap. Freeze the model version before evaluation. |
| Final passage candidates and evidence budget | **Up to 24 passages across K2 papers and 2,048 Qwen tokens** | Use identical deduplication, packing, source diversity, and citation rules. Evaluate 4,096 separately as a budget comparison. |

**Start with K1 = 20 and K2 = 5.** Both count papers. The 100-passage corpus search and the final 24-passage candidate limit serve different stages.

### Controlled comparison and acceptance checks

1. **Hold the shared settings fixed.** Use the same corpus, queries, BGE model, and index snapshot. Keep the reranker and its input, K1/K2, passage ranking, evidence budget, Qwen version, generation settings, and citation instructions the same. The main variable is the source of K1 paper candidates. Use queries without a specified paper ID for the full comparison. QASPER questions with a known paper can separately test passage retrieval and answering.
2. **Tune on validation data and report on a held-out test set.** Freeze K1/K2 for both pipelines and the abstract threshold for Adaptive RAG. Report how many labeled relevant papers exist in the fixed corpus. If using LitSearch, align paper IDs and report the eligible queries and how the subset differs from the official full-corpus benchmark.
3. **Record metrics at each stage.** Track Recall@K1 before reranking, Recall@K2 and nDCG@K2 after reranking, evidence coverage, Answer F1 where applicable, citation support, and behavior when evidence is insufficient. Record the number of candidates contributed by each index to help locate missed papers.
4. **Measure complete latency.** Time abstract retrieval, threshold filtering, corpus-wide full-text search, within-paper passage search, reranking, and generation. Report end-to-end p50/p95 under matched hardware, warm-up, and cache conditions. Track the rate of full-text fallback and compare latency alongside answer and citation quality.
5. **Inspect the case where abstracts fill K1.** Relevant papers whose key terms appear only in the body can be missed. Record those failures in the evaluation. If warranted, use validation data to test an extension that reserves a small number of candidate slots for full-text retrieval.

All three pipelines are available in the [ResearchPilot app](../implementations/rag_app.py) through the Traditional RAG, Adaptive RAG, and Adaptive Hybrid RAG options. They share the [paper retrieval and reranking implementation](../implementations/researchpilot/paper_retrieval.py). The CPU reranker is `BAAI/bge-reranker-base`, loaded on first use. **Retrieval details** shows candidates from each index, retained papers, whether corpus-wide full-text search ran, and stage timings.

Set `RAG_INDEX_ROOT` to a directory containing `anthology_abstracts` and `arxiv_fulltext`, or use the default `data/vectordb`. Adaptive RAG limits abstract retrieval to the papers in that full-text index. Traditional RAG reads the full-text index only. The existing cache can exercise both pipelines before the fixed 10,000-paper bundle arrives. `RAG_K1`, `RAG_K2`, and `RAG_ABSTRACT_THRESHOLD` default to **20, 5, and 0.55**. **Calibrate the provisional 0.55 threshold before evaluation.** The sections below describe the existing baseline demo.

## Current baseline architecture

```mermaid
flowchart TD
    U["Enter a question and optionally an ACL paper ID"] --> P{"Specific paper ID?"}
    P -- "Yes" --> I["Select the paper by ACL ID"]
    P -- "No" --> Q["Encode the query with BGE"]
    Q --> A["Search the FAISS title and abstract index for the top 20 papers"]
    I --> M{"User selects retrieval mode"}
    A --> M
    M -- "Abstracts" --> S["Retrieve abstracts in paper rank order"]
    M -- "Cached full text" --> F["Search up to 5 cached papers and keep up to 24 passages"]
    F --> B["Add abstracts from the top five candidates without passage hits"]
    S --> E["Deduplicate, assign evidence IDs, and pack using the Qwen tokenizer"]
    B --> E
    E --> L["Call local Qwen3-8B through the llama.cpp API"]
    L --> V["Check citation IDs against evidence sent to Qwen"]
    V --> W["Show the answer, evidence text, and paper links in Streamlit"]
```

BGE encodes text, FAISS searches for similar vectors, and Qwen generates answers. BGE runs on the CPU and Qwen uses the RTX 3080. Both ranking levels use inner product on normalized vectors, which is equivalent to cosine similarity. Paper ranking selects the search scope. Passages within that scope are ranked by passage similarity.

The demo reads `anthology_abstracts` and `arxiv_fulltext` from [data-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v1). The former contains 136,547 paper vectors and the release lists 13,232 cached full-text chunks. To expand coverage, load a compatible index and metadata pair with matching ACL IDs and a compatible embedding model.

## Current parameters and evidence

| Parameter | Current value | Rationale |
| --- | --- | --- |
| Embedding | `BAAI/bge-base-en-v1.5` using the index's model, query prefix, and length settings | Keep query vectors compatible with stored vectors. |
| Paper candidates | Top 20 | Existing LitSearch Recall@20 is 0.665 and Recall@5 is 0.507. |
| Full-text search scope | Up to 5 candidates with cached full text | Bound passage search while preserving multiple sources. |
| Passage candidates | Top 24 total | Leave room for deduplication and passages of different lengths. Tune end to end. |
| Chunking | `section-192-hdremb` | Reuse the section-aware index. Titles and sections are included in embeddings. |
| Evidence budget | 2,048 tokens | Count text, titles, section names, and citation labels with the generator tokenizer. Skip candidates that would exceed the budget. |
| Model service | Qwen3-8B Q4_K_M via llama.cpp CUDA, reasoning off, one concurrent slot | Reuse the local model server on the RTX 3080. |
| Model context | 8,192 tokens | Check the rendered prompt plus 1,024 generation tokens and a 128-token margin. |
| Generation | Up to 1,024 tokens, temperature 0.2 | Keep evidence-grounded answers concise while allowing room for citations. |

In the [QASPER evidence experiment](https://github.com/linuslin0516/ResearchPilot/commit/3cb95c4), section-based chunking improved average coverage from 65.61% at 1,024 tokens to 80.80% at 2,048 with the target paper known. That experiment counted tokens with the BGE tokenizer. The app counts tokens with the Qwen tokenizer. Answer quality and citation support require separate end-to-end evaluation.

## Implementation and code locations

1. **Load data.** The [retriever](../implementations/researchpilot/rag.py) loads both FAISS indexes and their Parquet metadata, checking that row counts match. A supplied ACL ID selects the paper directly. Otherwise the app runs paper-level similarity search.
2. **Retrieve evidence.** [Full-text search](../implementations/researchpilot/fulltext.py) ranks passages within selected ACL IDs. The multi-paper option moves each represented paper's highest-ranked hit ahead of its remaining hits. Available abstracts can provide limited evidence when no passage is found.
3. **Pack evidence and generate.** The [generator](../implementations/researchpilot/rag.py) deduplicates by paper ID and text, then assigns labels such as `[E1]`. It checks length with the llama.cpp template and tokenization endpoints before calling `/v1/chat/completions`.
4. **Validate and display citations.** The [app](../implementations/rag_app.py) links valid citation IDs to evidence cards with the exact supplied text, section, ACL paper page, and arXiv source where available. ID validation establishes that a citation points to supplied evidence. Assess whether the evidence supports the claim through review.

## Run and validate on the RTX 3080 host

1. Download and extract the prebuilt indexes. Check that both index directories contain `index.faiss`, `meta.parquet`, and `config.json`.
2. Start Qwen using the [local model deployment guide](../local-llm/README.md). Check `http://127.0.0.1:8000/health` and `/v1/models`.
3. Install the project retrieval dependencies and Streamlit. Run from the repository root:

   ```powershell
   python -m streamlit run rag_app.py --server.address 127.0.0.1
   ```

4. Open `http://127.0.0.1:8501/` in a browser **on the RTX 3080 host**. Try an abstract question, a full-text question with a known paper, and a question with insufficient evidence. Record candidates, passages, answers, and citations, and open citations to inspect their source text.
5. After validating the local pipeline, implement automated routing and multi-step retrieval before moving to GCP. Automatic routing based on evidence sufficiency, live full-text fetching, BM25, and cross-paper experiments are follow-up work.
