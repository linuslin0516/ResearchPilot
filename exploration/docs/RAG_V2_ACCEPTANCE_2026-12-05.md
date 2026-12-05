[English](RAG_V2_ACCEPTANCE_2026-12-05.en.md) | [简体中文](RAG_V2_ACCEPTANCE_2026-12-05.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="rag-v2-functional-acceptance-record--functional-acceptance"></a>

# RAG V2 功能验收记录 / Functional acceptance

2026-12-05，`codex/rag-v2-design` 分支，基于 Michael `f76a18e`。本记录是实现验收，不是新一轮 50 题质量评测，不报告准确率涨幅。旧 150 份回答和原评分未改动。

<a id="verified"></a>

## 已验证

- 14 项离线测试通过：`python -m unittest discover -s tests -v`。包含摘要 dense 默认不加载向量索引、启用可选分支不关闭必选分支、证据预算和原文、去重保留否定/不同数字、单次补查、最多四次 LLM 调用、320 次重排硬上限、无效审核引句、非法引用、重复截断、实体归属及无效 paper_id 不泄漏到全库检索。
- Python 语法检查通过；新 CLI 帮助包含 `--abstract-dense`、`--fulltext-directory` 和 `--evidence-budget`。
- Streamlit AppTest 默认页面无异常；默认模式为 `traditional`，**Include abstract semantic search** 默认 false。只测试页面，不部署服务、不提交检索。沙箱中的第一次 UI 测试挂起并被终止，允许本地运行后的有超时测试通过。
- 使用现有 10,679 篇论文、419,133 个 `section-384-hdremb` 正文向量和真实本机 Qwen，运行 Traditional、新 Adaptive V2，以及摘要 dense 开启后的检索检查。确认必选两路均有候选，默认关闭时没有初始化摘要向量索引。
- 对 V2 的每一块实际输入证据，逐一核对索引中对应 paper_id/chunk_id 的原文字符窗口和原始 chunk SHA-256。所有窗口一致，未修改索引。

<a id="real-check-conditions-and-results"></a>

## 真实检查条件和结果

使用原隔离实验的 384 索引快照，不混入 titlefix；BGE 和 CrossEncoder 使用 CPU，既有 RTX 3080 Qwen3-8B Q4_K_M 服务位于本机。模型从已有离线缓存加载。未重建、覆盖或上传 192/384 索引。

检查问题：`In the original DPR paper, what training batch size and hard negative source are used?`

| 最终验收运行 | Traditional hybrid | Adaptive V2 |
|---|---:|---:|
| 实际 evidence tokens（含标题与编号） | 4,063 | 4,068 |
| LLM 调用 | 1 | 4 |
| 召回轮数 | 1 | 2 |
| V2 重排对数 | 不适用 | 196 / 上限 320 |
| 正常生成结束 | 是 | 是 |
| V2 最终状态 | 不适用 | `partial_or_insufficient` |
| 该次观测耗时 | 11.52 秒 | 43.20 秒 |

上述耗时仅是单次功能观测，两条路径缓存/预热状态和采样设置不同，**不能作为平均时延、速度比或质量结论**。当前 Traditional 温度 0.2，V2 为 0；正式对照需统一设置。

两组最终答案均给出 batch size 128、BM25 负样本。V2 的关键引用来自 Re2G 对 DPR 的描述，而非已识别的原 DPR 论文，因此归属检查保持不确定并触发修订，最终状态仍是部分/证据不足。不能把这个状态改成成功来美化结果，也不能把缺少原始来源等同于答案必错。

<a id="issues-found-and-fixed"></a>

## 发现并修正的问题

首轮功能检查虽然满足预算和来源窗口约束，新 RAG 却把后续工作的训练设置误归给原 DPR；Qwen 审核也误判为已回答。此后增加了：

1. 根据用户写出的缩写和实际语料标题进行保守解析，保护明确命名论文的候选，并对其定向选段；不写死评测论文 ID。
2. 原始方法问题使用其他论文引句时，确定性校验强制降为归属未核验，不能仅因模型审核赞同而通过。
3. 子问评分使用各自检索到的候选次序，避免所有子问只检查原问题排名最靠前的几段。

这些修正后重新运行了同一功能检查。首轮输出保留在本地 `data/raw/rag-v2-acceptance/live.json`，修正后输出为 `live-final.json`；两份均未作为正式测试集指标。上线前仍需验证开放问题、更多方法别名、跨论文问题、同一论文不同实验和冲突证据。

<a id="reproduction-and-outputs"></a>

## 复现与产物

```bash
python -m unittest discover -s tests -v
python scripts/check_rag_v2.py --index-root /path/to/original-384-index-root --output data/raw/rag-v2-acceptance/live-final.json
```

索引根目录包含共享 `papers_abstracts` 和指向独立 384 数据的 `papers_fulltext`。运行时须使用配套数据快照及本机模型服务。测试脚本只读索引；原始答案、实际输入来源和逐阶段记录保存到用户指定输出路径，并被 `data/raw/` 的 Git 忽略规则排除。

代码入口：[传统混合召回](../implementations/researchpilot/paper_retrieval.py)、[新流程](../implementations/researchpilot/adaptive_v2.py)、[自动测试](../evaluation/tests/test_rag_v2.py)、[真实验收脚本](../data_pipeline/scripts/check_rag_v2.py)。架构与当前限制见 [完整设计](RAG_V2_DESIGN.zh-CN.md)。
