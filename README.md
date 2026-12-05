[English](README.md) | [简体中文](README.zh-CN.md)

[All bilingual reports and guides](reports/README.md)

# ResearchPilot

CS 6120 NLP final project (Yen-Wei Lin, Chen-Yen Wu, Zhenyu Wang).

**The selected deployment RAG is Group A: focused hybrid recall with the original single-answer prompt.**

| Directory | Purpose |
|---|---|
| [deployment/](deployment/README.md) | Standalone runtime, Streamlit UI, CLI, container configuration and final architecture |
| [exploration/](exploration/README.md) | Historical Traditional / Adaptive / Hybrid implementations, data pipelines, evaluation tools and reports |
| [data/](deployment/docs/ASSETS.md) | Shared existing assets; runtime indexes and raw papers are external mounts, not duplicated into the deployment build |

Start with the [deployment guide](deployment/README.md) and [final architecture](deployment/docs/ARCHITECTURE.en.md) ([English](deployment/docs/ARCHITECTURE.en.md)).

The deployment pipeline uses mandatory full-text dense and lexical recall, optional abstract dense (off by default), method localization, literal subqueries, scoped body keyword recall, deduplication, at most 48 CrossEncoder pairs, at most 24 evidence chunks, and a **4096-token evidence budget**. Generation uses the Group A prompt, one answer call and no LLM audit.

Repository organization is complete; this is not a claim that a cloud service has been provisioned. The retained historical data releases remain at their existing Git LFS paths to avoid breaking published references. Do not use the title-corrected release as if it were the original A/B evaluation corpus; see the asset guide.

Historical context: [project history](exploration/docs/PROJECT_HISTORY.md), [data decisions](exploration/docs/DATA.md), [old-to-new paths](exploration/path-map.json).
