# Traditional Hybrid and Adaptive V2: implementation

[Detailed Chinese specification and diagrams](RAG_V2_DESIGN.zh-CN.md) · [Historical V1 architecture](RAG_ARCHITECTURE.en.md)

December 5, 2026. The user approved implementation and merging into Michael with a revised recall contract: **body dense and title/abstract BM25 are mandatory; abstract dense is optional and defaults off.** The code is merged into Michael but has not been deployed. Functional acceptance does not establish a quality improvement.

## Two pipelines

```mermaid
flowchart TD
    Q["Question"] --> D["Mandatory BGE body dense"]
    Q --> B["Mandatory title and abstract BM25"]
    Q -. "User opt-in only" .-> A["Optional abstract dense"]
    D --> F["Equal-weight paper RRF, k 60"]
    B --> F
    A --> F
    F --> T["Traditional: paper rerank, passages, 4096-token packing, one generation"]
    F --> V["Adaptive V2: subquestions, entity alignment, final passage rerank and dedup"]
    V --> E["Provisional evidence checks and at most one targeted retrieval round"]
    E --> G["Generate, audit, at most one revision"]
```

Hybrid means dense plus lexical retrieval; BGE remains the semantic encoder. BM25 covers titles and abstracts, not full text. Turning off abstract dense does not disable lexical access to abstract text, but it avoids loading/querying the abstract vector index. There are no reserved abstract candidate slots or abstract-count gates on body recall.

`traditional` now uses mandatory hybrid recall. `traditional-v1` preserves the previous dense-only retrieval. `adaptive` and `adaptive-hybrid` remain legacy abstract-first modes; `adaptive-v2` is the new pipeline. Explicit paper-ID requests remain scoped to that paper rather than performing global recall.

Each enabled recall branch contributes `1/(60+rank)` per unique paper. Body search expands through 100/200/400 hits toward at most `max(40,K1)` papers. Each other branch returns up to the same paper count. New entry points default to K1=20, K2=10 and 4096 evidence tokens, with at most 24 packed passages.

## Bounded adaptive processing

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

Run `python -m unittest discover -s tests -v` for offline contracts. `scripts/check_rag_v2.py --index-root PATH --output PATH` runs small read-only live acceptance, not an accuracy benchmark. See [acceptance record](RAG_V2_ACCEPTANCE_2026-12-05.md).

The existing 50 questions are development/regression data. A quality claim needs a held-out set, frozen data/model/settings, paired execution order and ablations separating recall, passage selection and answer checks. Measure correctness, completeness, fully correct rate, evidence precision/recall, extra errors and latency/cost. Runtime Qwen self-review is not the evaluation gold standard.
