[English](README.md) | [简体中文](README.zh-CN.md)

# Bilingual documentation and report index

All repository Markdown reports and guides are paired below. Historical records retain their original dates, configurations and results; they do not describe the current deployment. Machine-readable JSON/CSV, hashes, code samples, model identifiers and raw evidence remain in their original form for reproducibility. Translations do not represent new experiments.

| Document / 文档 | English | 简体中文 |
|---|---|---|
| `README.md` | [English](../README.md) | [中文](../README.zh-CN.md) |
| `deployment/README.md` | [English](../deployment/README.md) | [中文](../deployment/README.zh-CN.md) |
| `deployment/cloud/README.md` | [English](../deployment/cloud/README.md) | [中文](../deployment/cloud/README.zh-CN.md) |
| `deployment/cloud/VALIDATION.md` | [English](../deployment/cloud/VALIDATION.md) | [中文](../deployment/cloud/VALIDATION.zh-CN.md) |
| `deployment/docs/ASSETS.md` | [English](../deployment/docs/ASSETS.md) | [中文](../deployment/docs/ASSETS.zh-CN.md) |
| `deployment/docs/VALIDATION.md` | [English](../deployment/docs/VALIDATION.md) | [中文](../deployment/docs/VALIDATION.zh-CN.md) |
| `exploration/README.md` | [English](../exploration/README.md) | [中文](../exploration/README.zh-CN.md) |
| `exploration/data_pipeline/README.md` | [English](../exploration/data_pipeline/README.md) | [中文](../exploration/data_pipeline/README.zh-CN.md) |
| `exploration/data_pipeline/scripts/neighbor_expansion_experiment.md` | [English](../exploration/data_pipeline/scripts/neighbor_expansion_experiment.md) | [中文](../exploration/data_pipeline/scripts/neighbor_expansion_experiment.zh-CN.md) |
| `exploration/docs/DATA.md` | [English](../exploration/docs/DATA.md) | [中文](../exploration/docs/DATA.zh-CN.md) |
| `exploration/docs/EMBEDDING_TITLEFIX_1606_09375.md` | [English](../exploration/docs/EMBEDDING_TITLEFIX_1606_09375.md) | [中文](../exploration/docs/EMBEDDING_TITLEFIX_1606_09375.zh-CN.md) |
| `exploration/docs/PROJECT_HISTORY.md` | [English](../exploration/docs/PROJECT_HISTORY.md) | [中文](../exploration/docs/PROJECT_HISTORY.zh-CN.md) |
| `exploration/docs/RAG_ACCEPTANCE_2026-12-04.md` | [English](../exploration/docs/RAG_ACCEPTANCE_2026-12-04.md) | [中文](../exploration/docs/RAG_ACCEPTANCE_2026-12-04.zh-CN.md) |
| `exploration/docs/RAG_V2_ACCEPTANCE_2026-12-05.en.md` | [English](../exploration/docs/RAG_V2_ACCEPTANCE_2026-12-05.en.md) | [中文](../exploration/docs/RAG_V2_ACCEPTANCE_2026-12-05.md) |
| `exploration/evaluation/README.md` | [English](../exploration/evaluation/README.md) | [中文](../exploration/evaluation/README.zh-CN.md) |
| `exploration/experiments/focused48-ab14-2026-12-05/README.md` | [English](../exploration/experiments/focused48-ab14-2026-12-05/README.md) | [中文](../exploration/experiments/focused48-ab14-2026-12-05/README.zh-CN.md) |
| `exploration/experiments/rag-v2-36-paired-2026-12-05/README.en.md` | [English](../exploration/experiments/rag-v2-36-paired-2026-12-05/README.en.md) | [中文](../exploration/experiments/rag-v2-36-paired-2026-12-05/README.md) |
| `exploration/local-llm/DEPLOYMENT_LOG_2026-12-04.md` | [English](../exploration/local-llm/DEPLOYMENT_LOG_2026-12-04.md) | [中文](../exploration/local-llm/DEPLOYMENT_LOG_2026-12-04.zh-CN.md) |
| `exploration/local-llm/MODELS.md` | [English](../exploration/local-llm/MODELS.md) | [中文](../exploration/local-llm/MODELS.zh-CN.md) |
| `exploration/local-llm/README.md` | [English](../exploration/local-llm/README.md) | [中文](../exploration/local-llm/README.zh-CN.md) |
| `reports/TEST_REPORT.en.md` | [English](TEST_REPORT.en.md) | [中文](TEST_REPORT.zh-CN.md) |
| `deployment/docs/ARCHITECTURE.en.md` | [English](../deployment/docs/ARCHITECTURE.en.md) | [中文](../deployment/docs/ARCHITECTURE.zh-CN.md) |
| `exploration/docs/RAG_ARCHITECTURE.en.md` | [English](../exploration/docs/RAG_ARCHITECTURE.en.md) | [中文](../exploration/docs/RAG_ARCHITECTURE.zh-CN.md) |
| `exploration/docs/RAG_V2_DESIGN.en.md` | [English](../exploration/docs/RAG_V2_DESIGN.en.md) | [中文](../exploration/docs/RAG_V2_DESIGN.zh-CN.md) |
| Final project report / 最终项目报告 | [PDF](FINAL_PROJECT_REPORT.pdf) · [LaTeX](FINAL_PROJECT_REPORT.tex) | [PDF](FINAL_PROJECT_REPORT.zh-CN.pdf) · [LaTeX](FINAL_PROJECT_REPORT.zh-CN.tex) |

The Chinese PDF has four pages and embeds a Chinese font. Build the Chinese LaTeX with XeLaTeX, or use the supplied ReportLab renderer: `python reports/build_chinese_pdf.py --font /path/to/ChineseFont.ttf`. The renderer accepts a compatible TTF/TTC font; the default is Windows SimSun. Run from the repository root.

Audit: inspected the 138 tracked paths at revision `b39bb3b`; added missing counterparts for 21 Markdown documents and aligned the 3 existing language pairs. Verified paired numeric literals (normalizing month names), unchanged code fences in newly translated guides, local Markdown destinations, and four-page PDF output. The Chinese PDF was visually checked page by page.

[One-minute presentation and bilingual script](presentation/README.md)
