[English](README.md) | [简体中文](README.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../deployment/README.md) for the current application.

# Exploration archive

The deployed default is [Group A](../deployment/README.md). This directory preserves previous work; it is not imported by deployment.

| Location | Contents |
|---|---|
| `implementations/researchpilot/` | Historical Traditional, Adaptive, Hybrid, A/B prompt options and on-demand full-text implementation |
| `implementations/rag_app.py` | Historical multi-mode Streamlit UI |
| `data_pipeline/scripts/` | Original build/evaluation/CLI scripts, with script dependencies adjusted for relocation |
| `evaluation/tests/` | Historical offline contract tests |
| `experiments/` | Published experiment reports and tracked result snapshots |
| `docs/` | Historical architecture, acceptance, data decisions and project README |
| `local-llm/` | Historical Windows multi-model serving and benchmarking tools |

[Old-to-new file mapping](path-map.json) lists every tracked relocation. Archived documentation records the parameters at the time; commands that use old `scripts/` paths should now use `exploration/data_pipeline/scripts/`. Historical data scripts continue to use shared repository-root `data/`, so local raw data/indexes are not moved or overwritten. Previously tracked processed result snapshots live in `experiments/results/`; scripts produce new results under the shared local data directory. Untracked private answers/rubrics remain in their existing local locations and are not published by this change.

From the repository root:

```bash
PYTHONPATH=exploration/implementations python -m unittest discover -s exploration/evaluation/tests -v
python exploration/data_pipeline/scripts/traditional_48_focused_rag.py --help
PYTHONPATH=exploration/implementations python -m streamlit run exploration/implementations/rag_app.py
```

Install `exploration/requirements.txt` for historical rebuild dependencies (plus Streamlit for the historical UI). Historical notebooks/local experiment runners that import `researchpilot` from the old root need `PYTHONPATH=exploration/implementations`. Do not treat the archived focused CLI's B prompt as the deployment default; use `deployment/scripts/run_rag.py` for A.
