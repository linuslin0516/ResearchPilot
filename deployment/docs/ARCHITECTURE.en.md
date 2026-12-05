[English](ARCHITECTURE.en.md) | [简体中文](ARCHITECTURE.zh-CN.md)

# Final deployment architecture: Group A

The deployment uses the focused retrieval implementation from `a0d5849` and the original single-answer prompt. Itemized Group B answers and historical Adaptive/Hybrid audit loops remain exploration code.

```mermaid
flowchart TD
    Q[Question and optional paper_id] --> M[Corpus method localization and literal subqueries]
    M --> D[Full-text dense recall]
    M --> K[Title and abstract BM25]
    M --> O[Optional abstract dense, off by default]
    D --> S[Initial hybrid candidates and paper scope]
    K --> S
    O --> S
    S --> F[Global subquery dense plus scoped dense and body BM25]
    F --> U[Same-title identical-text deduplication and RRF]
    U --> C[CrossEncoder reranking of at most 48 chunks]
    C --> E[Facet and method coverage selection of at most 24 chunks]
    E --> P[Ordered packing into 4096 evidence tokens]
    P --> A[One Qwen answer using the original prompt]
    A --> R[Answer and cited source text]
```

Method aliases come only from corpus titles, abstract self-descriptions and project names. Scoped keyword recall covers resolved papers and up to 12 initial candidate papers. Selection prioritizes subquestion and method coverage at the existing 0.5 threshold, then fills by score. Deduplication only merges whitespace-equivalent text under the same normalized title; it preserves differing numbers and negations. The shared `section-384-hdremb` assets are external, and optional abstract dense is explicitly exposed in both CLI and UI. The archived 14-question results explain the choice of A; they are not full-corpus or 50-question performance guarantees.

Question → corpus-derived method localization and at most six literal question fragments → full-text dense + title/abstract BM25 + optional abstract dense (off) → scoped dense/body BM25 and global subquery dense → title-and-text deduplication/RRF → at most 48 CrossEncoder pairs → facet/entity-aware selection of at most 24 chunks → 4096-token evidence packing → one original-prompt Qwen answer with citations.

Explicit paper IDs restrict scope without a global fallback. Ambiguous method aliases stay unresolved. Method-paper labels do not prove semantic support. Candidate coverage rules are retained from the experiment; no gold answers or evaluation IDs are used. Packing includes headers and skips blocks that do not fit; 24 selected chunks need not all reach the model.

The generator never receives the retrieval fragments as a checklist. There is no LLM planner, audit or repair. No-evidence answers require no generation; the normal path makes one answer call plus tokenization/template API calls. Unknown citation IDs and truncated generation fail explicitly.

Runtime: `service.py`, shared by the CLI and Streamlit frontend. Read-only `fulltext.py` has no data-download, conversion or index-write dependency. Data and model serving are external. BGE-base-en-v1.5 and bge-reranker-base execute on CPU (four threads); Qwen3-8B Q4_K_M is served on a GPU. Reranker revision `2cfc18c9415c912f9d8155881c133215df768a70`, max pair length 512, batch 32. Evidence 4096, output 1024, context 8192, reserve 128, temperature 0.2, reasoning off.

See [Chinese detailed architecture](ARCHITECTURE.zh-CN.md), [asset provenance](ASSETS.md) and [validation](VALIDATION.md). Cloud infrastructure has not been provisioned by this repository reorganization.
