[English](RAG_V2_ACCEPTANCE_2026-12-05.en.md) | [简体中文](RAG_V2_ACCEPTANCE_2026-12-05.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# RAG V2 Functional Acceptance Record / Functional Acceptance

2026-12-05, `codex/rag-v2-design` branch, based on Michael `f76a18e`. This record is for implementation acceptance, not a new round of 50-question quality evaluation, and does not report accuracy improvement. The old 150 answerss and original scoring remain unchanged.

## Verified

- 14 offline tests passed: `python -m unittest discover -s tests -v`. Includes abstract dense default not loading vector index, enabling optional branch without turning off mandatory branch, evidence budget and original text, deduplication retaining negation/different numbers, single-time recheck, maximum of four LLM calls, hard limit of 320 reranking pairs, invalid review quote, illegal reference, duplicate truncation, entity attribution and invalid paper_id not leaking to full library search.
- Python syntax check passed; new CLI help includes `--abstract-dense`, `--fulltext-directory` and `--evidence-budget`.
- Streamlit AppTest default page has no abnormalities; default mode is `traditional`, **Include abstract semantic search** default false. Only test the page, not deploy service, not submit search. The first UI test in sandbox was suspended and terminated, allowing local run with timeout test to pass.
- Using existing 10,679 papers, 419,133 `section-384-hdremb` body vectors and real local Qwen, run Traditional, new Adaptive V2, and retrieval check with abstract dense enabled. Confirm mandatory two-way candidates are available, default disabled no initialization of abstract vector index.
- For each actual input evidence of V2, verify the original text character window and original chunk SHA-256 corresponding to paper_id/chunk_id in the index. All windows are consistent, and the index was not modified.

## Real Check Conditions and Results

Use the original isolated experiment's 384 index snapshot, without titlefix; BGE and CrossEncoder use CPU, existing RTX 3080 Qwen3-8B Q4_K_M service is on the local machine. Models are loaded from existing offline cache. No rebuilding, overwriting or uploading 192/384 index.

Check question: `In the original DPR paper, what training batch size and hard negative source are used?`

| Final acceptance run | Traditional hybrid | Adaptive V2 |
|---|---:|---:|
| Actual evidence tokens (including title and number) | 4,063 | 4,068 |
| LLM calls | 1 | 4 |
| Recall rounds | 1 | 2 |
| V2 re-ranking pairs | Not applicable | 196 / upper limit 320 |
| Normal generation end | Yes | Yes |
| V2 final status | Not applicable | `partial_or_insufficient` |
| Time for this observation | 11.52 seconds | 43.20 seconds |

The above time is only for a single functional observation; the two paths have different cache/preheating states and sampling settings, **cannot be used as average latency, speed ratio or quality conclusion**. Current Traditional temperature 0.2, V2 is 0; formal comparison needs to have the same settings.

Both groups of final answers provided batch size 128, BM25 negative samples. The key references of V2 come from Re2G's description of DPR, not from the already identified original DPR paper, so the attribution check remains uncertain and triggers revision, and the final status is still partial/insufficient evidence. This status cannot be changed to success to beautify the results, nor can the lack of original sources be equated to the answer being necessarily wrong.

## Issues Found and Fixed

The first round of functional checks, although meeting the budget and source window constraints, mistakenly attributed the subsequent training settings to the original DPR; Qwen review also mistakenly judged as already answered. Subsequently, the following were added:

1. Conservatively parse based on the user's written abbreviation and actual corpus title, protect the candidates of clearly named papers, and direct selection of segments; do not hardcode evaluation paper ID.
2. When the original method problem uses other paper quotes, deterministic verification is forced to be unverified attribution, cannot pass only because the model review agrees.
3. Sub-question scoring uses the retrieval order of their own candidates, avoiding all sub-questions only checking the top few segments of the original question.

These fixes were then re-run the same functional check. The first-round output is preserved locally at `data/raw/rag-v2-acceptance/live.json`, and the fixed output is at `live-final.json`; both are not used as formal test set metrics. Verification of open-ended questions, more method aliases, cross-paper questions, same paper different experiments and conflicting evidence is still needed before launch.

## Reproduction and Outputs

```bash
python -m unittest discover -s tests -v
python scripts/check_rag_v2.py --index-root /path/to/original-384-index-root --output data/raw/rag-v2-acceptance/live-final.json
```

The index root directory contains shared `papers_abstracts` and a pointer to independent 384 data `papers_fulltext`. When running, use the accompanying data snapshot and local model service. The test script is read-only for the index; original answers, actual input sources, and step-by-step records are saved to the user-specified output path and are excluded by `data/raw/`'s Git ignore rules.

Code entry: [Traditional hybrid retrieval](../implementations/researchpilot/paper_retrieval.py), [New process](../implementations/researchpilot/adaptive_v2.py), [Automated tests](../evaluation/tests/test_rag_v2.py), [Real acceptance script](../data_pipeline/scripts/check_rag_v2.py). Architecture and current limitations are seen in [Complete design](RAG_V2_DESIGN.en.md).
