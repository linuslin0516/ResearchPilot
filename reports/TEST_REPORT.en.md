[English](TEST_REPORT.en.md) | [简体中文](TEST_REPORT.zh-CN.md)

# ResearchPilot Test Report

2026-12-5 · CS 6120 · Local RTX 3080

## 1. Current 50-question Paired Comparison

Group A fully answered 33/50 questions correctly, compared with 29/50 for Traditional 48→24. Group A's main advantage is fewer missed answers, with an average of 1.49 seconds more used. The question set was used for project iteration, and the results of this round are used for comparison between two fixed implementations.

| Metric | Group A | Traditional 48→24 |
|---|---:|---:|
| Correctness of attempted points | 93.06% | 91.77% |
| Correct completeness (equal weight per question) | 89.82% | 82.56% |
| Fully correct questions | 33/50（66%） | 29/50（58%） |
| Citation support for answered points | 89.31% | 88.61% |
| Correct and citation-supported completeness | 84.40% | 78.16% |
| Fully correct with sufficient citations | 31/50 | 26/50 |
| Explicit complete abstention | 0 | 1 |
| Technical failure / retry | 0／0 | 0／0 |
| Average / median response | 19.34／18.70 seconds | 17.85／17.18 seconds |
| P95 response | 22.69 seconds | 21.67 seconds |
| Average retrieval and re-ranking | 16.06 seconds | 14.36 seconds |
| Average generation request | 2.83 seconds | 3.03 seconds |

### Experimental Setup and Scoring

The same frozen evaluation set was used. 50 questions were drawn from 20 purposively sampled papers in the corpus, including 27 single-paragraph questions, 13 multi-paragraph questions, and 10 cross-paper questions, totaling 182 scoring points. The experimental code was based on `c360f4d`, using the original data-v2 of 10,679 papers, abstract indexes, and 419,133 main text vectors (`section-384-hdremb`). The local Qwen3-8B Q4_K_M ran inference on RTX 3080, with BGE encoding and re-ranking using CPU 4 threads. Both groups used 4,096 evidence tokens, 8,192 context, 1,024 output limits, and temperature 0.2. After warm-up, they were run alternately in the same random question order, each performing retrieval, packing, and generation, with timing excluding initialization and warm-up.

Traditional combined full-text vectors with title/abstract keyword results, re-ranking up to 48 blocks and retaining up to 24 blocks. Group A added method-name localization, literal sub-question recall, deduplication, and coverage-prioritized chunk selection. Both groups used the same original answer prompt and single-generation. This is a comparison of the entire retrieval scheme, without individual ablation.

Correct points are counted as 1, partially correct as 0.5, and errors or omissions as 0. Correctness of attempted points excludes omissions, while completeness retains all required points and weights equally per question. Full correctness requires all required points to be correct with no substantial additional errors or important unresolved assertions. Reference support is checked separately to see if the corresponding text supports the answered required points. The 100 answers across both groups ended normally, with no evidence exceeding the budget. 1,500 packing blocks, including 230 referenced blocks, can be restored from index spans and original corpus. Semantic support of references is verified by the assistant according to fixed standards for each question.

### Result Interpretation

- Both groups were fully correct on 24 questions; only Group A was fully correct on 9, only Traditional on 5, and neither on 12. Group A missed 9 required points, while Traditional missed 24. On BYOL questions, Group A answered four settings, while Traditional explicitly abstained.
- Group A correctly reconstructed the original paper's training scale of the Transformer in one question but mixed subsequent BERT analysis into the explanation of positional encoding in another. For the LoRA question, the evidence included LayerNorm and bias, but both groups still missed the answer, indicating that errors can also occur during the generation phase.
- Under lenient interpretations of both borderline grading decisions, Traditional's full correctness rate increased from 58% to 62%, while Group A's was 66%. This round was executed only once, without fixed sampling seed, and the scoring was not independently reviewed by human blind reviewers. The results cannot establish significance or generalization accuracy for unseen problems.

## 2. Historical Chunking and Retrieval Experiment

In the early QASPER strategy screening, the dense coverage of the body text using the 1,024-token budget was: fixed 512/128 window 41.14%, fixed 256/64 window 50.15%, no title paragraph retrieval 61.47%, section-192 with headers included only in embeddings 63.27%. The subsequent three chunking comparisons changed the packing rules, and only within the same group could direct comparisons be made.

QASPER's subsequent comparisons used 1,278 questions that can match evidence in the official test set, and 410 papers, among which 367 questions with multi-paragraph evidence. The retrieval scope was limited to known correct papers, using the same BGE model and packing rules. Coverage is the proportion of annotated evidence text that was selected.

| Evidence Budget | Method | Overall Coverage | Multi-paragraph Coverage | All evidence items ≥50% (overall) | All evidence items ≥50% (multi-paragraph) |
|---:|---|---:|---:|---:|---:|
| 1,024 | Paragraph | 66.12% | 56.93% | 57.98% | 32.43% |
| 1,024 | Section-192 | 65.61% | 58.16% | 58.92% | 38.15% |
| 1,024 | Paragraph retrieval with neighbor expansion | 63.11% | 56.47% | 55.87% | 34.60% |
| 2,048 | Paragraph | 81.72% | 73.73% | 74.57% | 51.77% |
| 2,048 | Section-192 | 80.80% | 75.26% | 74.96% | 56.13% |
| 2,048 | Paragraph retrieval with neighbor expansion | 79.95% | 74.61% | 73.63% | 56.40% |
| 4,096 | Paragraph | 94.38% | 91.82% | 91.00% | 80.65% |
| 4,096 | Section-192 | 93.84% | 91.61% | 91.00% | 82.29% |
| 4,096 | Paragraph retrieval with neighbor expansion | 94.11% | 92.07% | 90.85% | 82.29% |

Paragraph retrieval leads in overall average coverage at the 1,024 and 2,048 budgets, while section-based splitting leads in multi-paragraph average coverage. Under the 2,048-token, adjacent supplementation leads in the multi-paragraph question's all-evidence indicators by 0.27 percentage points over the section method. QASPER metrics reflect evidence coverage within known papers, while LitSearch measures cross-paper ranking, and 50 question experiments measure end-to-end answer quality.

The 4,096-token comparison was executed on RTX 3080 (code `3cb95c4`). The section method and adjacent supplementation are tied in the all-evidence indicators for multi-paragraph questions; all three methods' overall coverage exceeds 93%. The token density of annotated evidence per question, macro-averaged, is paragraph retrieval 5.3394%, section-192 5.5273%, paragraph retrieval with adjacent paragraphs 5.3530%. The denominator is the number of times the retrieved body text tokens are counted, with repetitions counted; text not marked by the first annotator may still provide semantic support.

A separate 192 vs 384 experiment was rebuilt with two sets of chunking on the same batch of QASPER questions, with fixed same fp16 embedding, fp16 storage, 48-token long segment window overlap and 4,096-token budget. When 192→384, overall coverage 93.7588%→94.5662%, multi-paragraph coverage 91.6075%→92.1590%, multi-paragraph all-evidence coverage at least half 82.2888%→83.3787%, overall annotated evidence density 5.5273%→5.3271%. This indicates a small coverage gain and density cost under fixed packing budget; the 192 baseline of this set should be compared with the same round 384. Currently, both groups of 50 questions use 384, without isolating the impact of chunk size on the final answer. QASPER's 4,096 is calculated based on the BGE tokenizer for the body text, while production is calculated based on the Qwen tokenizer for the body text and title, with different standards.

The full library 192 and 384 both cover 10,679 papers, with body vectors reduced from 739,151 to 419,133, and body index and related files reduced from about 1.36 GB to about 0.86 GB. The pure construction of 384 index takes about 717 seconds. The average of independent candidate reconstruction, sorting, and packing micro-benchmarks are 0.527 ms and 0.289 ms; it excludes disk access, encoding, abstract retrieval and generation, and cannot replace end-to-end latency.

LitSearch's historical dense baseline has R@5, R@20, and nDCG@10 of 0.5073, 0.6652, and 0.4488 respectively on independent corpora.

## 3. Historical Generation Comparison and Online Acceptance

| Historical Experiments | Supported Conclusions |
|---|---|
| Early 50-question Three-group Evaluation (150 attempts) | Traditional／Adaptive／Hybrid Adaptive all correct respectively 33／21／25 questions, completeness respectively 83.45%／64.20%／70.62%; Hybrid had 1 generation failure. Early versions and latency configurations differ from this round. |
| 36 Question Pairing Experiment (Early Stopping) | New Traditional and old Traditional completeness respectively 79.81% and 80.49%. New Adaptive V2 completeness is 83.33%, but average time is 47.16 seconds, compared to new Traditional's 9.64 seconds. This comparison changes multiple components simultaneously. |
| 14 Historical Lost-Points Questions Prompt Diagnosis | Under the same retrieval evidence, Group A completeness is 86.64%, while Group B with item-by-item prompts is 77.86%. Group A was selected for deployment. The lost-point questions were purposefully selected. |
| GCP Group A Function Acceptance | Public web pages can generate on-site, references can jump to paragraphs and papers. BERT takes about 39.52 seconds, and after restart, LoRA takes about 48.54 seconds. Cloud testing includes web pages and initialization impact, which differs from the local preheated benchmark timing. |

## Appendix: Records and Sources

- This round's per-question answering, scoring, configuration, verification, and reproduction scripts are saved by the experimental group in the 3080 host project's `experiment-reports/groupA-traditional48-full50-2026-12-05.zip`, with 149 files, compressed package SHA-256 is `80c880299e10c2a7a22c96f7e3a549ddca8353d2a25711ca318c433f8b3c6c1a`.
- [Early Block Scanning](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/results/chunking_results_test_bge-base-en-v1.5.json) · [1,024-token comparison](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/data_pipeline/scripts/neighbor_expansion_experiment.md) · [2,048-token Results](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/results/qasper_neighbor_expansion_test_2048.json) · [LitSearch](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/results/litsearch_dense_baseline.json)
- [36 Question Pairing](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/rag-v2-36-paired-2026-12-05/README.md) · [14 Question Diagnosis](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/focused48-ab14-2026-12-05/README.md) · [GCP Acceptance](https://github.com/linuslin0516/ResearchPilot/blob/Michael/deployment/cloud/VALIDATION.md)
