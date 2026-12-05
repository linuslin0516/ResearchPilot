[English](neighbor_expansion_experiment.md) | [简体中文](neighbor_expansion_experiment.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../../deployment/README.md) for the current application.

# QASPER neighboring-paragraph retrieval experiment

The experiment compares dense retrieval within each question's known paper on the
official QASPER v0.3 test split. It uses the same questions and first-annotator gold
evidence matching as the existing chunking experiment. Questions without matched
evidence are excluded. The multi-paragraph subset requires at least two distinct
matched body paragraphs. Captions remain eligible evidence but do not count
toward the number of body paragraphs.

The three methods use BAAI/bge-base-en-v1.5, normalized embeddings, the same query
prefix, and a 1,024-token retrieval context budget. Paper and section headers
inform embeddings only. The shared packing rule skips chunks that do not fit
and continues down the ranking. This differs from the old experiment's
stop-on-overflow rule and its first-chunk exception.

- **Paragraph:** score each paragraph or caption independently.
- **Section:** use the existing `section-192-hdremb` chunker.
- **Paragraph plus neighbors:** reuse paragraph rankings. Visit each hit followed
  by its immediate previous and next body paragraphs when they belong to the same
  section. Visit each unit at most once. Captions do not expand.

Evidence coverage merges overlapping selected spans and averages the covered
character fraction across evidence items and then across questions.
`full_at_50_percent` is the fraction of questions whose every matched evidence
item is at least half covered. Neither metric requires answer generation.

To reproduce after installing the experiment dependencies and downloading QASPER:

```sh
python -c 'import runpy; runpy.run_path("scripts/02_download_benchmarks.py")["qasper"]()'
python scripts/10_eval_neighbor_expansion.py --split test
```

The JSON result is written to `data/processed/qasper_neighbor_expansion_test.json`.

The recorded run uses the model snapshot
`a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`, Sentence Transformers 6.3.0,
Transformers 5.25.1, and PyTorch 2.15.0 on Apple MPS.

The input JSON SHA-256 is
`6e29ad410e6e39aa1936017fb965b30a20eb2e7751997f55b97c9d281aa884e5`.
See the [QASPER paper](https://aclanthology.org/2021.naacl-main.365/) for the
annotation protocol. First-annotator scoring can undercount alternative valid
evidence. This experiment measures retrieval given the correct paper, so the
results do not measure paper discovery or answer correctness.

## Test results

| Method | Overall coverage (1,278 questions) | Multi-paragraph coverage (367 questions) | Overall all-evidence ≥50% | Multi-paragraph all-evidence ≥50% |
| --- | ---: | ---: | ---: | ---: |
| Paragraph | 66.12% | 56.93% | 57.98% | 32.43% |
| Section | 65.61% | 58.16% | 58.92% | 38.15% |
| Paragraph plus neighbors | 63.11% | 56.47% | 55.87% | 34.60% |

Paragraph retrieval leads on mean overall coverage by 0.51 percentage points
over section retrieval. Section retrieval has the highest multi-paragraph
coverage and the highest all-evidence success rate in both groups. Immediate
expansion raises the multi-paragraph all-evidence success rate by 2.18 points
versus paragraph retrieval, but reduces mean coverage in both groups. In this
experiment, immediate expansion does not improve on the section strategy.
These are descriptive comparisons.
