[English](README.md) | [简体中文](README.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../deployment/README.zh-CN.md)。

<a id="exploration-archive"></a>

# 探索档案

部署的默认选项是 [Group A](../deployment/README.zh-CN.md)。此目录保留了之前的成果；它不会被部署导入。

| 位置 | 内容 |
|---|---|
| `implementations/researchpilot/` | 历史传统、自适应、混合、A/B 提示选项和按需全文实现 |
| `implementations/rag_app.py` | 历史多模式 Streamlit 用户界面 |
| `data_pipeline/scripts/` | 原始构建/评估/CLI 脚本，脚本依赖关系已调整以适应迁移 |
| `evaluation/tests/` | 历史离线契约测试 |
| `experiments/` | 发布的实验报告和跟踪结果快照 |
| `docs/` | 历史架构、验收、数据决策和项目 README |
| `local-llm/` | 历史 Windows 多模型服务和基准测试工具 |

[旧到新文件映射](path-map.json) 列出了所有跟踪的迁移。归档文档记录了当时的参数；使用旧 `scripts/` 路径的命令现在应使用 `exploration/data_pipeline/scripts/`。历史数据脚本继续使用共享仓库根目录 `data/`，因此本地原始数据/索引不会被移动或覆盖。之前跟踪的处理结果快照存放在 `experiments/results/`；脚本在共享本地数据目录下生成新的结果。未跟踪的私有答案/评分标准仍保留在其现有本地位置，不会因此次更改而发布。

从仓库根目录：

```bash
PYTHONPATH=exploration/implementations python -m unittest discover -s exploration/evaluation/tests -v
python exploration/data_pipeline/scripts/traditional_48_focused_rag.py --help
PYTHONPATH=exploration/implementations python -m streamlit run exploration/implementations/rag_app.py
```

安装 `exploration/requirements.txt` 以获取历史重建依赖项（加上 Streamlit 用于历史用户界面）。导入 `researchpilot` 从旧根目录的历史笔记本/本地实验运行器需要 `PYTHONPATH=exploration/implementations`。不要将归档的聚焦 CLI 的 B 提示视为部署默认选项；使用 `deployment/scripts/run_rag.py` 进行 A。
