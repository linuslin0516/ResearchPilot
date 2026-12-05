# Adaptive / Hybrid RAG V2 Proposal

[Full Chinese specification and diagrams](RAG_V2_DESIGN.zh-CN.md) · [Current implementation](RAG_ARCHITECTURE.en.md)

**Proposed, awaiting approval; not implemented.** December 4, 2026. This branch contains documentation only. The linked Chinese specification defines the detailed parameters and evaluation contract; this page is an English overview. No application changes, index builds or new answer generation are included.

## Motivation

The existing 50-question, 150-run review found 33 / 21 / 25 fully correct answers for Traditional / Adaptive / Hybrid. These are AI-assisted item-level judgments, not blinded human gold labels. The questions emphasize full-text details, so they do not establish universal superiority of Traditional RAG.

Adaptive invoked global full-text fallback in only 4/50 runs. Hybrid never invoked it in its 49 complete retrieval traces; one failed run lacks a complete trace. Candidate count is therefore a poor substitute for evidence sufficiency. Other failures include repetitive passages crowding the context, confusing later methods with original methods, omitting facts already present, and truncated output. Identical Adaptive/Hybrid requests for N12 and N13 produced different outcomes; not every difference is a retrieval failure.

## Proposed architecture

```mermaid
flowchart TD
    Q["Question and bounded subquestion plan"] --> A["Abstract dense retrieval"]
    Q --> F["Global full-text dense retrieval: always enabled"]
    Q --> B["Hybrid only: title and abstract BM25"]
    A --> U["Paper fusion and quotas: K1 20"]
    F --> U
    B --> U
    U --> R["Paper reranking: K2 10"]
    R --> P["Passage retrieval, reranking and source-span deduplication"]
    P --> C["Subquestion-aware packing: at most 24 passages and 4096 tokens"]
    C --> E["Check evidence for each subquestion"]
    E --> T{"Missing evidence and retry available?"}
    T -->|"Yes: once"| X["Targeted joint retrieval and complete repacking"]
    X --> U
    T -->|"No"| G["Generate supported full or partial answer"]
    G --> V["Check omissions, citations, attribution and truncation"]
    V --> H["At most one evidence-constrained revision"]
    H --> O["Validate and deliver with unresolved items identified"]
```

Both V2 modes always retrieve from abstracts and global full text. Hybrid adds title/abstract BM25, not a new full-text BM25 index. Normalize branch ranks with `f(r)=61/(60+r)`, missing papers scoring zero. Hybrid averages its two abstract branches. Both modes then weight the abstract and body families equally. This prevents two abstract routes from automatically outweighing full text.

Initial candidates are up to 40 papers per abstract branch and up to 40 unique papers from 100/200/400 full-text hits. Reserve six candidates from each family, optionally protect up to four high-confidence explicitly named entities, and fill the deduplicated pool to K1=20. Rerank at most two representative windows per paper and retain K2=10. The 0.55 threshold is a diagnostic reference, not a global-body retrieval gate or truth probability.

Final passage selection considers the question and at most eight subquestions, reranks up to 120 candidate windows, deduplicates source overlaps, and prioritizes supported subquestions and comparison entities. Use a soft four-passage limit per paper with logged exceptions. Limit CrossEncoder work to 320 pairs across the entire request, including retry work, and respect its 512-token input-pair limit using traceable windows.

The single expansion round permits at most two targeted queries for unresolved items. Its counter never resets on re-entry. Repack the entire evidence context rather than appending another budget. The **4096 Qwen-token evidence cap includes headers and citation IDs**. Reassign citation mappings after repacking; preserve paper ID, chunk ID, section, offsets and source hashes. Selected quotations must match the original text.

## Evidence and answer checks

Track each subquestion's entity, experiment scope, requested fact and unit, evidence IDs, exact quotation spans, and supported/missing/conflicting/budget-limited state. Supported is provisional, not proof of truth. Distinguish missing retrieval from evidence removed during packing. Missing evidence for one item should produce a partial answer, not refusal of all supported items.

Check answers for omissions, invalid citations, incorrect units, source conflicts and method attribution. Do not transfer RocketQA parameters to DPR or audio CAV-MAE details to visual MAE. Avoid unnecessary unsupported additions. Exact text matching and Qwen self-review cannot establish semantic entailment or replace independent evaluation.

Permit at most four Qwen calls: optional planning (512 output tokens), draft (1024), optional audit (768), and optional revision (1024). Simple questions can use rule-based planning. The revision allowance also covers truncation recovery; it does not trigger another retrieval loop. Failed auditing remains unverified. Exhausted retries or repeated output truncation remain explicit incomplete outcomes.

Check full prompts against the 8192-token context limit with a 128-token margin using the actual tokenizer. Do not silently drop evidence or increase the answer budget for one arm.

## Data, evaluation and approval

Keep the same data-v2 10,679 papers, shared abstracts and raw text, existing 419,133-vector full-text 384 index, BGE base English v1.5, BGE reranker base and local Qwen3-8B Q4_K_M. Do not overwrite the 192 or 384 indexes. Freeze hashes and revisions; do not silently mix the original experiment snapshot with Michael's title correction. A corrected snapshot requires the same data for all arms and a refreshed baseline.

Retain all three V1 controls. Evaluate joint retrieval, then passage reranking/deduplication, then bounded subquestion checks. Include Traditional with the same V2 postprocessing to separate retrieval-source effects from shared downstream improvements. Log actual prompts, cache state, latency p50/p95, model calls, reranker pairs, tokens, retries and failures. Warm up and alternate paired run order. Temperature zero reduces variability but does not guarantee determinism; repeats at the previous temperature 0.2 are a separate comparison.

Measure paper recall, per-subquestion evidence coverage, packing loss, passage relevance precision, supported-token fraction, answer correctness/completeness/full correctness and extra errors. Specify annotation denominators and allow valid alternative sources; missing a designated gold passage is not sufficient to label evidence irrelevant. Separate deterministic checks from independent answer review; do not treat Qwen self-review as ground truth.

The existing 50 questions are now development/regression data. General improvement claims require a new held-out set from the same corpus, split by source-paper groups and cross-paper connected components. No gold answers, paper IDs or rubrics may enter runtime planning. Do not substitute the older five-question set.

All new parameters are unvalidated starting settings. Verify hard constraints and rollback first; numerical quality gains require measurement. **Implement only after the user approves the detailed design.**
