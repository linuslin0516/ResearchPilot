[English](ARCHITECTURE.en.md) | [简体中文](ARCHITECTURE.zh-CN.md)

<a id="final-deployment-architecture-group-a"></a>

# 最终部署架构：A组

用户已选择A组。迁移自 `a0d5849` 的优化召回，生成保持原提示。B组逐项回答、Adaptive审核/补检索循环及历史Traditional均在探索目录保留，不是部署模式。

```mermaid
flowchart TD
    Q[问题与可选paper_id] --> M[语料方法名定位与规则子问拆分]
    M --> D[全文Dense召回]
    M --> K[标题与摘要BM25]
    M --> O[可选摘要Dense 默认关闭]
    D --> S[初始混合候选与论文范围]
    K --> S
    O --> S
    S --> F[子问全库Dense与范围内Dense和正文BM25]
    F --> U[同标题相同正文去重与RRF融合]
    U --> C[最多48块 CrossEncoder重排]
    C --> E[按子问和方法覆盖选取最多24块]
    E --> P[原顺序装填 4096证据tokens]
    P --> A[Qwen原提示 单次回答]
    A --> R[答案与引用原文]
```

方法定位只基于语料标题、摘要中的自称和仓库名称；歧义名称不强行归属。子问是最多6个原问题片段，不包含标准答案。范围内关键词召回覆盖已定位论文及初始候选的最多12篇论文，另有全库子问Dense。显式paper_id限制检索范围，不会失败后自动转全库。

融合候选最多48块，每块最多一次CrossEncoder打分；子问及方法覆盖保留规则在现有0.5阈值下选取，随后按分数补满最多24块。去重只合并同规范化标题下空白等价的正文，不合并不同数值或否定内容。命中方法论文的标签不代表证据已完成语义验证。

证据按既定顺序装填，块及标题一起计算tokens，超预算块跳过；24块不是全部必然进入上下文。A组原提示要求基于证据回答并引用，但不传入检索产生的子问清单。无额外LLM审核或修复调用。空证据直接返回证据不足，正常路径最多一次回答调用；token计数和模板API请求不属于额外生成。

固定参数：BGE-base-en-v1.5；section-384-hdremb；CrossEncoder bge-reranker-base revision `2cfc18c9415c912f9d8155881c133215df768a70`、pair最大512、batch32；正文CPU检索/重排4线程；Qwen3-8B Q4_K_M由独立GPU服务提供；4096证据、1024输出、8192上下文、128预留、温度0.2、reasoning关闭。

`backend/researchpilot/service.py`是唯一部署流程；`scripts/run_rag.py`与`frontend/app.py`共同调用它。`optimized48.py`保留实验实现；`fulltext.py`只读现有索引，已去除下载、转换和写索引路径。运行资产通过环境变量指定，不依赖仓库根目录或探索脚本。摘要Dense在CLI和界面均为显式可选，默认关闭。

数据资产不随代码迁移。当前Git LFS标题修正版与A/B使用的原384资产有版本差异，见[资产说明](ASSETS.zh-CN.md)。本次未重新进行质量实验；归档14题结果只用于解释为何选择A组，不作为全库或50题效果保证。

生成结果含未知引用编号或发生输出截断时，系统明确返回失败。仓库整理本身没有配置云基础设施；独立云端部署的验收状态见 `deployment/cloud/` 中的记录。
