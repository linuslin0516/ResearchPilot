[English](TEST_REPORT.en.md) | [简体中文](TEST_REPORT.zh-CN.md)

# ResearchPilot 测试报告

2026 年 12 月 5 日 · CS 6120 · 本地 RTX 3080

<a id="1-this-round-50-question-pairing-comparison"></a>

## 1. 本轮 50 题配对对照

Group A 完全答对 33/50 题，Traditional 48→24 完全答对 29/50 题。Group A 的主要优势是少漏答，平均多用 1.49 秒。题集曾用于项目迭代，本轮结果用于比较两项固定实现。

| 指标 | Group A | Traditional 48→24 |
|---|---:|---:|
| 已尝试要点正确性 | 93.06% | 91.77% |
| 正确完整性（每题等权） | 89.82% | 82.56% |
| 整题完全正确 | 33/50（66%） | 29/50（58%） |
| 已答要点引用支持 | 89.31% | 88.61% |
| 正确且有引用支持的完整性 | 84.40% | 78.16% |
| 整题全对且引用充分 | 31/50 | 26/50 |
| 明确完全拒答 | 0 | 1 |
| 技术失败／重试 | 0／0 | 0／0 |
| 平均／中位响应 | 19.34／18.70 秒 | 17.85／17.18 秒 |
| P95 响应 | 22.69 秒 | 21.67 秒 |
| 平均检索与重排 | 16.06 秒 | 14.36 秒 |
| 平均生成请求 | 2.83 秒 | 3.03 秒 |

<a id="experimental-setup-and-scoring"></a>

### 实验设置与评分

使用同一份冻结评测集。50 道题来自语料中的 20 篇目的抽样论文，包含 27 道单段题、13 道多段题和 10 道跨论文题，共 182 个评分要点。实验代码基于 `c360f4d`，共用原版 data-v2 的 10,679 篇论文、摘要索引及 419,133 个正文向量（`section-384-hdremb`）。本机 Qwen3-8B Q4_K_M 在 RTX 3080 推理，BGE 编码与重排使用 CPU 4 线程。两组均为 4,096 证据 tokens、8,192 上下文、1,024 输出上限、温度 0.2。各自预热后，按同一随机题序交替先后运行，各自检索、装填和生成，计时排除初始化与预热。

Traditional 将全文向量与标题/摘要关键词结果融合，重排最多 48 块并保留最多 24 块。Group A 增加方法名定位、字面子问召回、去重与覆盖优先选块。两组均使用同一原回答提示和单次生成。这是整套检索方案的对照，尚未逐项消融。

正确要点记 1，部分正确记 0.5，错误或遗漏记 0。已尝试要点正确性排除遗漏，完整性保留所有必答点并按题等权。完全正确要求所有必答点正确且无实质额外错误或重要未决断言。引用支持单独检查对应文本是否支持已答要求要点。两组 100 份回答均正常结束，证据没有超预算。1,500 个装填块，包括 230 个被引用块，均可由索引跨度和原始语料还原。引用的语义支持由助手按固定标准逐题复核。

<a id="result-interpretation"></a>

### 结果解释

- 两组均全对 24 题，只有 Group A 全对 9 题，只有 Traditional 全对 5 题，均未全对 12 题。Group A 遗漏 9 个必答点，Traditional 遗漏 24 个。BYOL 题上 Group A 回答了四个设置，Traditional 明确拒答。
- Group A 在一题正确还原 Transformer 原论文训练规模，但在另一题将后续 BERT 分析混入位置编码解释。LoRA 题的证据已包含 LayerNorm 和 bias，两组仍漏答，表明错误也会发生在生成阶段。
- 两个边界判分都按宽松解释时，Traditional 的全对率从 58% 升至 62%，Group A 为 66%。本轮仅执行一次，未固定采样 seed，评分未经独立人工盲审。结果无法确立显著性或未见问题的泛化准确率。

<a id="2-historical-chunking-and-retrieval-experiment"></a>

## 2. 历史分块与检索实验

早期 QASPER 策略筛选中，使用 1,024-token 预算的正文 dense 覆盖率为：固定 512/128 窗口 41.14%，固定 256/64 窗口 50.15%，无标题逐段 61.47%，章节 192 且标题仅进入 embedding 为 63.27%。后续三种分块对照改变了装填规则，同一组内才可直接比较。

QASPER 后续对照使用官方测试集中可匹配证据的 1,278 道题、410 篇论文，其中 367 道多段证据题。检索范围限定为已知正确论文，使用相同 BGE 模型与装填规则。覆盖率是标注证据文本被选中部分的覆盖比例。

| 证据预算 | 方法 | 整体覆盖 | 多段覆盖 | 整体全部证据各覆盖 ≥50% | 多段全部证据各覆盖 ≥50% |
|---:|---|---:|---:|---:|---:|
| 1,024 | 逐段 | 66.12% | 56.93% | 57.98% | 32.43% |
| 1,024 | 章节 192 | 65.61% | 58.16% | 58.92% | 38.15% |
| 1,024 | 逐段并补相邻段落 | 63.11% | 56.47% | 55.87% | 34.60% |
| 2,048 | 逐段 | 81.72% | 73.73% | 74.57% | 51.77% |
| 2,048 | 章节 192 | 80.80% | 75.26% | 74.96% | 56.13% |
| 2,048 | 逐段并补相邻段落 | 79.95% | 74.61% | 73.63% | 56.40% |
| 4,096 | 逐段 | 94.38% | 91.82% | 91.00% | 80.65% |
| 4,096 | 章节 192 | 93.84% | 91.61% | 91.00% | 82.29% |
| 4,096 | 逐段并补相邻段落 | 94.11% | 92.07% | 90.85% | 82.29% |

逐段检索在 1,024 和 2,048 预算的整体平均覆盖上领先，章节切分在多段平均覆盖上领先。2,048-token 下，相邻补全在多段题的全部证据指标上领先章节法 0.27 个百分点。QASPER 指标反映已知论文内的证据覆盖，LitSearch 测跨论文排序，50 题实验测端到端答案质量。

4,096-token 对照在 RTX 3080 上执行（代码 `3cb95c4`）。章节法与相邻补全在多段题的全部证据指标并列；三种方法的整体覆盖都超过 93%。同批题的标注证据 token 密度按题宏平均分别为逐段 5.3394%、章节 192 5.5273%、逐段补邻段 5.3530%。密度分母是检索正文 token 次数，重复照计；未被第一位标注者标出的文字仍可能提供语义支持。

单独的 192 对 384 实验在同一批 QASPER 题上重建两套分块，固定相同 fp16 embedding、fp16 存储、48-token 长段窗口重叠和 4,096-token 预算。192→384 时，整体覆盖 93.7588%→94.5662%，多段覆盖 91.6075%→92.1590%，多段全部证据各覆盖至少一半 82.2888%→83.3787%，整体标注证据密度 5.5273%→5.3271%。这表明固定装填预算下有小幅覆盖收益和密度代价；这组实验的 192 基线应与同轮 384 比较。当前 50 题的两组都用 384，没有隔离分块大小对最终答案的影响。QASPER 的 4,096 按 BGE tokenizer 计算正文，生产按 Qwen tokenizer 计算正文与标题，二者口径有别。

全库 192 和 384 都覆盖 10,679 篇论文，正文向量从 739,151 减至 419,133，正文索引及配套文件从约 1.36 GB 减至约 0.86 GB。384 索引纯构建约 717 秒。独立的候选重构、排序和装填微基准均值为 0.527 ms 和 0.289 ms；它排除磁盘、编码、摘要检索与生成，不能代替端到端时延。

LitSearch 的历史 dense baseline 在独立语料上的 R@5、R@20、nDCG@10 分别为 0.5073、0.6652、0.4488。

<a id="3-historical-generation-comparison-and-online-acceptance"></a>

## 3. 历史生成对照与上线验收

| 历史实验 | 可支持的结论 |
|---|---|
| 早期 50 题三组评估（150 次尝试） | Traditional／Adaptive／Hybrid Adaptive 全对分别为 33／21／25 题，完整性分别为 83.45%／64.20%／70.62%；Hybrid 有 1 次生成失败。早期版本及延迟配置与本轮有别。 |
| 36 题配对实验（提前停止） | 新 Traditional 与旧 Traditional 的完整性分别为 79.81% 和 80.49%。新 Adaptive V2 完整性为 83.33%，但平均耗时 47.16 秒，对比新 Traditional 的 9.64 秒。该比较同时改变多个部件。 |
| 14 道历史失分题的提示词诊断 | 相同检索证据下，Group A 完整性 86.64%，逐项提示的 Group B 为 77.86%，选用 Group A 上线。失分题是有目的选样。 |
| GCP Group A 功能验收 | 公开网页能现场生成，引用能跳到段落和论文。BERT 约 39.52 秒，重启后 LoRA 约 48.54 秒。云端实测包含网页及初始化影响，与本地预热后的 benchmark 计时口径不同。 |

<a id="appendix-records-and-sources"></a>

## 附录：记录与来源

- 本轮逐题回答、评分、配置、校验及复现脚本由实验组保存在 3080 主机项目的 `experiment-reports/groupA-traditional48-full50-2026-12-05.zip`，149 个文件，压缩包 SHA-256 为 `80c880299e10c2a7a22c96f7e3a549ddca8353d2a25711ca318c433f8b3c6c1a`。
- [早期分块扫描](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/results/chunking_results_test_bge-base-en-v1.5.json) · [1,024-token 对照](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/data_pipeline/scripts/neighbor_expansion_experiment.md) · [2,048-token 结果](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/results/qasper_neighbor_expansion_test_2048.json) · [LitSearch](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/results/litsearch_dense_baseline.json)
- [36 题配对](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/rag-v2-36-paired-2026-12-05/README.md) · [14 题诊断](https://github.com/linuslin0516/ResearchPilot/blob/Michael/exploration/experiments/focused48-ab14-2026-12-05/README.md) · [GCP 验收](https://github.com/linuslin0516/ResearchPilot/blob/Michael/deployment/cloud/VALIDATION.md)
