[English](README.en.md) | [简体中文](README.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../../deployment/README.md) for the current application.

# RAG Before and After Comparison: 36 Paired Questions (Early Stopping)

2026-12-05. Stopped early as per user request, completing **36 same questions and 72 new answers**, not the full 50 questions. The first three groups also only took the same 36 questions for recalculation. Testing has stopped, and no further questions were generated.

## Results

| Mode | Attempted-point correctness | Completeness | Fully Correct | Average Response Time |
|---|---:|---:|---:|---:|
| Before Modification Traditional | 92.54% | 80.49% | 23/36（63.89%） | 9.32 seconds |
| Before Modification Adaptive | 85.16% | 59.65% | 14/36（38.89%） | 8.87 seconds |
| Before Modification Hybrid Adaptive | 85.44% | 66.94% | 17/36（47.22%） | 9.36 seconds |
| After Modification Traditional | 91.81% | 79.81% | 22/36（61.11%） | 9.64 seconds |
| After Modification Adaptive V2 | 89.20% | 83.33% | 19/36（52.78%） | 47.16 seconds |

New Traditional compared to the old version: correct rate **−0.73**, completeness **−0.67**, fully correct rate **−2.78** percentage points, no improvement observed.

New Adaptive V2 compared to old Adaptive: correct rate **+4.04**, completeness **+23.68**, fully correct rate **+13.89** percentage points; compared to old Hybrid Adaptive: respectively **+3.76 / +16.39 / +5.56** percentage points.

New Adaptive V2 compared to new Traditional: completeness is higher by **3.52** percentage points, but fully correct is less by **3** questions, with average time about **4.9** times. More complete answers may still contain attribution errors or additional errors; the results of this round are not sufficient to prove that the additional overhead is worth it.

## Protocol and Scoring Criteria

- Used the completed 36 questions from the original 50 questions; took corresponding **136 points/group** from the original 182 independent scoring points. Uncompleted 14 questions are not filled with zeros and not included in the denominator. The list of questions is retained in the local report directory.
- Original data-v2 10,679 snapshots, 419,133 section-384-hdremb body vectors; no titlefix data or re-indexing was mixed in.
- Maximum evidence budget **4,096 Qwen tokens** (including titles/numbering), K1=20, K2=10, maximum of 24 blocks; both new modes default to disable dense abstract, dense body + title/abstract BM25 is mandatory.
- BGE query encoding, FAISS and CrossEncoder on CPU; Qwen3-8B Q4_K_M on local RTX 3080. CPU thread count 4.
- To maintain consistency with the old experiment, the runner uniformly set the temperature of all new model calls to 0.2; no changes were made to the default values of the production code. The production default temperature of new V2 remains 0.
- After preheating, each mode was paired and rotated according to the same random question order; natural cache effects were retained. Response time is the end-to-end average of the formal questions, including retrieval, re-ranking, planning, generation, review, and revision, excluding model loading and preheating. Attempts that were interrupted but not saved are not included in the pairing statistics.
- C=Correct (1), P=Partially correct/Explicitly qualified (0.5), W=Wrong (0), O=Omitted or explicitly not confirmed (0).
- Correct key points rate: (C+0.5P)/(C+P+W), excluding O; it is not the factual accuracy rate of all sentences.
- Complete accuracy: after scoring each question by the number of required points, the score is averaged equally for 36 questions.
- Fully correct: all required points are C, normal return, and no additional errors or unresolved important assertions have been found.

## Limitations

This round was directly reviewed by the assistant, not an independent blind evaluation by human; no internal Qwen self-check of the new RAG was used as a scoring label. The original question set has been used for design and diagnosis, so this is the result of early stopping on the development set, not a generalization conclusion on an unseen test set. The old and new prompts, retrieval processes, and call counts have changed simultaneously, so the gains cannot be strictly attributed to a single component. The old scoring and original results were not rewritten.

## Detailed Record Storage Location

This GitHub only released the summary report. The new and old answers, scoring, scoring criteria, time details, and checksums are saved locally in `data/raw/rag-v2-50-eval/` and the report organization directory; they were not released with this submission. The original request and retrieval context are saved in `data/raw/rag-v2-50-eval/results.json`.

Testing has been stopped as per user request, and no further 14 questions were completed.
