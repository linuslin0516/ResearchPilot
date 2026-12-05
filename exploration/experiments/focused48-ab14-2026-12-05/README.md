[English](README.md) | [简体中文](README.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../../deployment/README.md) for the current application.

# Focused recall A/B diagnostic — 2026-12-05

Historical result, **not rerun during repository reorganization**. Code `a0d5849`; original data-v2/384 corpus, 14 prior-failure questions, 62 rubric points per arm, 28 successful answers. A uses focused recall and the original prompt; B uses identical evidence and an itemized prompt. Evidence cap 4096; Qwen3-8B Q4_K_M on RTX 3080; embeddings/reranker CPU four threads.

| Metric | Previous 48→24 | A | B |
|---|---:|---:|---:|
| Attempted-point correctness | 78.72% | 92.11% | 81.90% |
| Per-question completeness | 59.14% | 86.64% | 77.86% |
| Fully correct | 4/14 | 7/14 | 5/14 |
| Mean charged response time | 17.81 s | 19.31 s | 20.35 s |
| Mean evidence tokens | 4056 | 4054 | 4054 |

A/B were charged the same once-per-question measured retrieval time plus their own packing/generation time; generation order alternated. The baseline is historical, not a simultaneous rerun. Rubric review was performed by the assistant, not an independent human blind review. Correctness excludes omitted points; completeness includes omissions and averages per question. Fully correct requires all points correct and no material extra error or unresolved claim.

This is a development subset selected for earlier failure, not an unbiased 50-question benchmark. One preliminary run with a short-subquestion filtering bug was excluded. Detailed answers/rubrics remain local. A was selected for final deployment; B introduced additional method confusion and incorrect elaboration in this run. See the [deployment architecture](../../../deployment/docs/ARCHITECTURE.en.md).
