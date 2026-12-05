[English](RAG_V2_DESIGN.en.md) | [简体中文](RAG_V2_DESIGN.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# Traditional Hybrid and Adaptive V2: implementation

[Detailed Chinese specification and diagrams](RAG_V2_DESIGN.zh-CN.md) · [Historical V1 architecture](RAG_ARCHITECTURE.en.md)

December 5, 2026. The user approved implementation and merging into Michael with a revised recall contract: **body dense and title/abstract BM25 are mandatory; abstract dense is optional and defaults off.** The code is merged into Michael but has not been deployed. Functional acceptance does not establish a quality improvement.



## Focused 48→24 recall and one itemized answer

```mermaid
flowchart TD
    Q[User question] --> M[Identify methods from corpus titles, abstracts and project links]
    Q --> S[Rule-based split into at most 6 explicit subquestions]
    M --> R[Original hybrid recall plus subquery dense and scoped body BM25]
    S --> R
    R --> D[Deduplicate identical text under the same title across IDs]
    D --> F[Facet and method coverage, at most 48 chunks]
    F --> X[CrossEncoder, at most 48 pairs]
    X --> T[Coverage-first selection above relevance threshold, at most 24 chunks]
    T --> P[4096-token packing]
    P --> G[One itemized answer, no LLM planning or audit]
```

Entry: `scripts/traditional_48_focused_rag.py`, mode `traditional-48-focused`. Preserve `traditional-48` as the baseline. See the Chinese specification for the full flowchart and parameter details.

Resolve up to four unique method title groups from corpus title prefixes/initialisms, abstract self-introductions and GitHub project slugs. Ambiguous title groups remain unresolved. Split literal question fragments into up to six subqueries without LLM calls or evaluation labels. Merge original hybrid recall with scoped dense/body BM25 (12 positive hits per route per subquery) and global subquery dense (12 hits). Scope includes resolved paper aliases and up to twelve initial candidate papers; explicit paper_id disables global fallback.

Deduplicate only identical whitespace-normalized text within a normalized title, preserving source IDs. RRF fusion prioritizes up to two candidates per facet and three query-matching candidates per resolved method, capped at 48. Score each once with its strongest retrieval subquery plus the original question (same CPU CrossEncoder, batches of 32, 512-token pair limit). For scores >=0.5 prioritize facet/entity coverage, then fill by score to 24. Preserve that order through 4096-token packing. Labels mark matched method papers or unverified attribution, not semantic support guarantees.

A uses focused retrieval with the old answer prompt. B uses identical packed evidence and a single itemized answer prompt emphasizing exact values, method/experiment attribution, per-part citations and partial insufficiency. No LLM planner/audit. Both use 4096 evidence tokens, 1024 output tokens, temperature 0.2. Retrieve once per question, alternate AB generation order and check packed evidence hashes. Report shared retrieval time plus each arm's measured answer/packing time; this is not independently rerun retrieval timing, and cache effects remain. The 14 prior failures are diagnostic development data.


## Separate Traditional 48→24 entry point

`python deployment/fallbacks/traditional_48_rag.py "QUESTION" --dataset data-v2 --index-root PATH`

```mermaid
flowchart LR
    Q[Question] --> H[Hybrid recall: Top48 chunks]
    H --> R[CrossEncoder on ONLY those 48]
    R --> T[Top24 chunks]
    T --> P[4096-token evidence packing]
    P --> G[One Qwen answer]
```

Mode `traditional-48` is separate from the exhaustive scoped-paper `traditional` mode. Mandatory body dense and title/abstract BM25, optional abstract dense off by default. Metadata paper rankings nominate their best dense chunk; fuse chunk rankings with equal-weight RRF k=60. Rerank only the resulting up-to-48 unique chunks; no paper expansion or K2 gate. Explicit paper_id uses scoped dense Top48 before reranking. K1 is fixed at 48, K2 unused, and --compare does not override reranked order.

Use the same CPU BAAI/bge-reranker-base, batches of 32, 512-token pair limit. Select up to 24 chunks, then whole-block packing within 4096 Qwen evidence tokens including headers. The Qwen model, answer prompt, temperature 0.2, 1024 output-token cap and citation checks are unchanged. Fewer candidates are allowed for a small scope. No planning, extra retrieval or answer audit.


## Traditional: chunk seeds and exhaustive scoped reranking

December 5 update: K1 now counts chunks (default 20), not papers. Traditional removes K2 paper filtering; Adaptive V2 retains its existing paper-level recall and K2 logic. The earlier 36-question results predate this change.

```mermaid
flowchart TD
    Q[Question] --> D[Global body dense chunks]
    Q --> B[Title and abstract BM25 papers]
    Q -. optional .-> A[Abstract dense papers]
    B --> M[Best dense chunk per nominated paper]
    A --> M
    D --> F[Chunk RRF: Top20 seeds]
    M --> F
    F --> P[Unique paper IDs: at most 20]
    P --> R[ALL nonempty chunks in scoped papers]
    R --> C[CrossEncoder batches of 32]
    C --> T[Top24 chunks]
    T --> E[4096 Qwen-token evidence packing]
    E --> G[Single answer generation]
```

Body dense returns max(40,K1) chunks. Title/abstract BM25 and optional abstract dense each nominate up to max(40,K1) papers, mapped to their best dense chunk in paper-ranking order. Fuse the chunk rankings with equal-weight RRF (k=60), then take K1. BM25 is still title/abstract lexical retrieval, not body BM25. Abstract dense defaults off.

Multiple seeds may belong to one paper; do not backfill to 20 papers. Enumerate and score every nonempty chunk in the selected papers without representative-paper filtering or a pre-rerank chunk cap. Sort by score, breaking ties by paper_id/chunk_id. Each reranker input still has a 512-token maximum with model truncation; scoring all chunks does not mean all text in each chunk fits that window.

Traditional ignores K2 for selection and preserves reranked order even with --compare. Explicit paper_id requests rerank only that paper. Trace records k1_unit=chunks, seed_chunk_ids, reranked_chunk_count, final_chunk_ids, final_reranker_scores, and k2=null. Top24 may not all fit the unchanged 4096-token whole-block packing budget, including headers. Exhaustive reranking can increase CPU latency; no new live quality or latency benchmark has been run.

Adaptive V2 continues to use mandatory body dense and title/abstract BM25 with optional abstract dense, paper-level RRF and K1/K2 filtering before its passage processing. Legacy modes are unchanged. See the Chinese specification for its full diagram.

## Bounded adaptive processing

```mermaid
flowchart TD
    Q[Question] --> S[Plan up to 8 subquestions with one Qwen call]
    S --> N[Conservatively resolve named method acronyms against corpus titles]
    N --> R[Mandatory body dense and BM25; optional abstract dense]
    R --> K[Fuse to K1 and rerank papers to K2]
    K --> P[Retrieve for question and subquestions, protecting named papers]
    P --> W[Traceable source windows, final reranking and deduplication]
    W --> C[Facet-aware packing: at most 24 chunks and 4096 tokens]
    C --> E[Check candidate support and budget gaps, not factual proof]
    E --> T{Gap remains and retry unused?}
    T -->|Yes: at most 2 targeted queries| R
    T -->|No| G[Answer by subquestion and mark missing parts]
    G --> A[One semantic audit with quote and citation-ID validation]
    A --> V{Revision needed and allowance remains?}
    V -->|Yes| X[One bounded revision without new retrieval]
    V -->|No| O[Answer, sources and unverified or incomplete status]
    X --> O
```

The retry counter is shared across the entire request and is never reset on re-entry. After retry, execution proceeds to answering regardless of sufficiency; revision cannot trigger retrieval. Failed calls already sent to the model also count toward the four-call limit. The system does not know the reference answer: it checks correspondence between question requirements, current evidence and the answer, and cannot guarantee detection of every implicit requirement.

The planner proposes up to eight subquestions using only the user question, falling back to the unsplit question on invalid output. It never reads evaluation labels. Conservative corpus-title prefix/acronym matching may protect up to four clearly named papers in K1/K2. Ambiguous names are unresolved; this is not comprehensive entity linking. Directed passage retrieval inside resolved papers helps prevent later extensions from crowding out the named original method.

Passage retrieval combines the original question and subquestions in round-robin order. The normal pool has at most 120 exact source windows. Reranking uses at most 512 input tokens per pair: query prefix 96, title/section prefix 48, source window 360 with stride 320. Normal paper/passage/subquestion comparisons are bounded by 40/120/80; retry work by 20/40/20, for a request maximum of 320 pairs.

Deduplication is deliberately conservative: whitespace-equivalent text within a paper or a fully contained window of the same chunk. It does not merge semantically similar claims from different experiments or discard negations/numbers. It is not a general semantic near-duplicate detector. Selection gives plausible subquestions first access and applies a soft four-passage-per-paper cap, relaxed only after other papers have had an opportunity.

Pre-generation checks use sigmoid reranker scores with a provisional 0.5 threshold, producing candidate_support, missing or budget_limited states. These are relevance heuristics, not entailment judgments; semantic_support_verified remains false. For resolved original-method questions, other papers alone do not pass the candidate check, potentially undercounting valid secondary evidence. At most two unresolved subqueries enter one retry round. Repack the whole 4096-token context rather than adding another budget.

Post-generation auditing returns per-item judgments, exact evidence quotes and answer excerpts. Deterministic validation rejects nonexistent quotes, invalid IDs and fabricated answer excerpts. For original-method questions, an audit citing a different paper is downgraded to attribution-unverified and may trigger one revision. Missing or incorrect answers, uncited output, unknown citations and truncation share the same revision allowance. Audit failure never means success. Revision receives no second semantic audit and remains unverified; repeated truncation remains incomplete.

There are at most four LLM calls: plan 512 output tokens, draft 1024, audit 768, revision 1024. V2 uses temperature zero. Traditional retains its previous temperature 0.2, so the implemented defaults are not an all-variables-controlled quality comparison. Every prompt is checked through the actual template/tokenizer against 8192 context tokens plus a 128-token margin. Evidence includes headers and citation IDs; oversized audit/revision prompts produce explicit failure rather than silent evidence deletion.

The first live trial exposed a real limitation: a later paper's DPR training setup was attributed to original DPR, and the model audit agreed. Corpus-title resolution and source-attribution guards were added in response. They reduce that specific failure mode but cannot establish general correctness. Open questions, unresolved aliases, multiple experiments in one paper and contradictory sources still need independent review.

## Interfaces, data and verification

Use `python scripts/traditional_rag.py "Question" --dataset data-v2 --index-root PATH` or `python scripts/adaptive_v2_rag.py "Question" --dataset data-v2 --index-root PATH`. Add `--abstract-dense` only when requested; `--fulltext-directory PATH` explicitly selects an existing 384 index without replacing 192. Python clients use `PaperRetriever(..., abstract_dense=False)` and `AdaptivePipeline(retriever, Generator()).run(question)`.

The existing Streamlit app includes an unchecked **Include abstract semantic search** checkbox for Traditional and Adaptive V2. Future frontends can reuse the same boolean. No frontend service was deployed. `RAG_FULLTEXT_DIRECTORY`, `RAG_K1` and `RAG_K2` configure deployment paths/counts. Indexes remain read-only; BGE and reranker stay on CPU, while the existing Qwen service can use RTX 3080.

V2 returns packed_sources, chunk/source hashes, exact chunk-relative offsets, source spans when available, recall routes, entity resolution, evidence states, draft audit, prompt hashes, call durations, pair counts and explicit errors. reviewed_provisional is not a correctness certificate. Preserve unverified, partial_or_insufficient and incomplete statuses in clients.

Run `python -m unittest discover -s tests -v` for offline contracts. `scripts/check_rag_v2.py --index-root PATH --output PATH` runs small read-only live acceptance, not an accuracy benchmark. See [acceptance record](RAG_V2_ACCEPTANCE_2026-12-05.en.md).

The existing 50 questions are development/regression data. A quality claim needs a held-out set, frozen data/model/settings, paired execution order and ablations separating recall, passage selection and answer checks. Measure correctness, completeness, fully correct rate, evidence precision/recall, extra errors and latency/cost. Runtime Qwen self-review is not the evaluation gold standard.

Preserve single-content-word requirements such as “which GPUs” and “target”. Use literal fragments in the answer checklist; prepend method names only to retrieval queries. A regression test covers short requirements.
