[English](README.md) | [简体中文](README.zh-CN.md)

# 中英双语文档与报告目录

下表覆盖仓库全部 Markdown 报告和指南。历史记录保留原来的日期、配置和结果，不代表当前部署状态。机器可读 JSON/CSV、哈希、代码示例、模型标识及原始证据保留原文以便复现；翻译不代表重新运行实验。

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

中文版 PDF 共四页并嵌入中文字体。可用 XeLaTeX 编译中文 LaTeX，或使用附带的 ReportLab 渲染脚本：`python reports/build_chinese_pdf.py --font /path/to/ChineseFont.ttf`。脚本接受兼容的 TTF/TTC 字体，默认使用 Windows 宋体；从仓库根目录运行。

核对记录：盘点 `b39bb3b` 版本的 138 个受跟踪路径，为 21 份 Markdown 文档补齐另一语言版本，并整理原有 3 组双语文档。已核对配对数字（月份名称统一后）、新译文代码块、本地 Markdown 链接和四页 PDF 输出；中文版 PDF 已逐页检查版面。

[一分钟 PPT 与中英对照演讲稿](presentation/README.zh-CN.md)
