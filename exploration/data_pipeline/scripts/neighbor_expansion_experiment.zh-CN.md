[English](neighbor_expansion_experiment.md) | [简体中文](neighbor_expansion_experiment.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../../deployment/README.zh-CN.md)。

<a id="qasper-neighboring-paragraph-retrieval-experiment"></a>

# QASPER 邻近段落检索实验

该实验在官方 QASPER v0.3 测试分割中，比较每个问题已知论文内的稠密检索。它使用与现有分块实验相同的题目和第一标注者标注证据匹配。没有匹配证据的问题将被排除。多段落子集要求至少有两个不同的匹配正文段落。图表说明仍可作为证据，但不计入正文段落的数量。

三种方法使用 BAAI/bge-base-en-v1.5, 归一化嵌入，相同的查询前缀，以及一个 1,024-token 检索上下文预算。论文和章节标题仅用于嵌入信息。共享的打包规则跳过预算装不下的块，并继续向下排序。这与旧实验的溢出停止规则及其第一个块例外不同。

- **段落：** 独立评分每个段落或图表说明。
- **章节：** 使用现有的 `section-192-hdremb` 分块器。
- **段落加邻近段落：** 重用段落排名。访问每个命中后，紧接着其立即前后的正文段落，当它们属于同一章节时。每个单元最多访问一次。图表说明不扩展。

证据覆盖合并重叠的选定跨度，并在证据项和问题之间平均覆盖字符比例。`full_at_50_percent` 是指每个匹配证据项至少被覆盖一半的问题比例。这两个指标都不需要生成答案。

在安装实验依赖项并下载 QASPER 后，可以复现该实验：

```sh
python -c 'import runpy; runpy.run_path("scripts/02_download_benchmarks.py")["qasper"]()'
python scripts/10_eval_neighbor_expansion.py --split test
```

JSON 结果写入到 `data/processed/qasper_neighbor_expansion_test.json`。

记录的运行使用模型快照
`a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`，Sentence Transformers 6.3.0,
Transformers 5.25.1, 和 PyTorch 2.15.0 在 Apple MPS 上运行。

输入 JSON SHA-256 是
`6e29ad410e6e39aa1936017fb965b30a20eb2e7751997f55b97c9d281aa884e5`。
请参阅 [QASPER 论文](https://aclanthology.org/2021.naacl-main.365/) 了解标注协议。第一标注者评分可能会低估替代的有效证据。该实验在给定正确论文的情况下进行检索，因此结果不衡量论文发现或答案正确性。

<a id="test-results"></a>

## 测试结果

| 方法 | 总覆盖率（1,278题） | 多段落覆盖率（367题） | 整体：每项证据均≥50% | 多段题：每项证据均≥50% |
| --- | ---: | ---: | ---: | ---: |
| 段落 | 66.12% | 56.93% | 57.98% | 32.43% |
| 小节 | 65.61% | 58.16% | 58.92% | 38.15% |
| 段落加邻近段落 | 63.11% | 56.47% | 55.87% | 34.60% |

段落检索在总覆盖率方面比小节检索高出0.51个百分点。小节检索在多段落覆盖率和两组的所有证据成功率方面均最高。立即扩展相较于段落检索，可将多段落所有证据成功率提高2.18点，但会降低两组的平均覆盖率。在本实验中，立即扩展并未优于小节策略。以上为描述性比较。
