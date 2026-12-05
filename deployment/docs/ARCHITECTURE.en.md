# Final deployment architecture: Group A

The deployment uses the focused retrieval implementation from `a0d5849` and the original single-answer prompt. Itemized Group B answers and historical Adaptive/Hybrid audit loops remain exploration code.

Question → corpus-derived method localization and at most six literal question fragments → full-text dense + title/abstract BM25 + optional abstract dense (off) → scoped dense/body BM25 and global subquery dense → title-and-text deduplication/RRF → at most 48 CrossEncoder pairs → facet/entity-aware selection of at most 24 chunks → 4096-token evidence packing → one original-prompt Qwen answer with citations.

Explicit paper IDs restrict scope without a global fallback. Ambiguous method aliases stay unresolved. Method-paper labels do not prove semantic support. Candidate coverage rules are retained from the experiment; no gold answers or evaluation IDs are used. Packing includes headers and skips blocks that do not fit; 24 selected chunks need not all reach the model.

The generator never receives the retrieval fragments as a checklist. There is no LLM planner, audit or repair. No-evidence answers require no generation; the normal path makes one answer call plus tokenization/template API calls. Unknown citation IDs and truncated generation fail explicitly.

Runtime: `service.py`, shared by the CLI and Streamlit frontend. Read-only `fulltext.py` has no data-download, conversion or index-write dependency. Data and model serving are external. BGE-base-en-v1.5 and bge-reranker-base execute on CPU (four threads); Qwen3-8B Q4_K_M is served on a GPU. Reranker revision `2cfc18c9415c912f9d8155881c133215df768a70`, max pair length 512, batch 32. Evidence 4096, output 1024, context 8192, reserve 128, temperature 0.2, reasoning off.

See [Chinese detailed architecture](ARCHITECTURE.zh-CN.md), [asset provenance](ASSETS.md) and [validation](VALIDATION.md). Cloud infrastructure has not been provisioned by this repository reorganization.
