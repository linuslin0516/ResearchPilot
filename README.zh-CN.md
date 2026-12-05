[English](README.md) | [简体中文](README.zh-CN.md)

[全部中英双语报告与指南](reports/README.zh-CN.md)

# ResearchPilot

CS 6120 NLP最终项目（Yen-Wei Lin, Chen-Yen Wu, Zhenyu Wang）。

**最终部署选择 Group A：聚焦混合召回配合原始单次回答提示。**

| 目录 | 用途 |
|---|---|
| [deployment/](deployment/README.zh-CN.md) | 独立运行时，Streamlit UI，CLI，容器配置和最终架构 |
| [exploration/](exploration/README.zh-CN.md) | 历史传统 / 自适应 / 混合实现，数据管道，评估工具和报告 |
| [data/](deployment/docs/ASSETS.zh-CN.md) | 共享现有资产；运行时索引和原始论文为外部挂载，不复制到部署构建中 |

从[部署指南](deployment/README.zh-CN.md)和[最终架构](deployment/docs/ARCHITECTURE.zh-CN.md) ([英文](deployment/docs/ARCHITECTURE.en.md))开始。

部署流水线使用强制的全文稠密和词法召回，可选的摘要稠密（默认关闭），方法定位，字面子查询，范围正文关键词召回，去重，最多48对CrossEncoder，最多24个证据片段，以及一个**4096个token的证据预算**。生成使用Group A提示，一次答案调用，不进行LLM审计。

仓库结构已完善；这不是声称已配置云服务。保留的历史数据发布仍位于其现有的Git LFS路径，以避免破坏已发布的引用。不要将标题修正后的发布当作原始A/B评估语料库使用；请参阅资产指南。

历史背景：[项目历史](exploration/docs/PROJECT_HISTORY.zh-CN.md)，[数据决策](exploration/docs/DATA.zh-CN.md)，[旧到新路径](exploration/path-map.json)。
