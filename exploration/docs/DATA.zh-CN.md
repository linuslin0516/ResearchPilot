[English](DATA.md) | [简体中文](DATA.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="researchpilot--data--vector-db"></a>

# ResearchPilot — 数据与向量数据库

以下所有内容都可以通过运行 `scripts/` 中的脚本进行复现（从仓库根目录按顺序运行）。
每个索引的嵌入模型：`BAAI/bge-base-en-v1.5`（768-d，归一化，内积 = 余弦）。
查询必须以 `Represent this sentence for searching relevant passages: ` 为前缀（存储在每个索引的 `config.json` 中）。

<a id="1-sources"></a>

## 1. 来源

| 来源 | 脚本 | 我们拥有什么 |
|---|---|---|
| ACL Anthology 批量 BibTeX（`anthology+abstracts.bib.gz`） | `01_parse_anthology.py` | 139,624 条目 → 在删除会议卷 / 前言后，得到 **136,547 篇论文**；**85,214（62.4%）包含摘要** |
| QASPER v0.3 | `02_download_benchmarks.py` | 1,585 篇论文 / **5,049 个问题**（训练集 888/2,593 · 验证集 281/1,005 · 测试集 416/1,451） |
| LitSearch | `02_download_benchmarks.py` | **597 个查询**；corpus_clean = 64,183 篇论文（S2 文献库 ID，不是 Anthology ID） |
| arXiv LaTeX（试点） | `06_fetch_arxiv_source.py`, `07_latex_to_json.py` | 从 Anthology 中采样的 1,000 篇论文（2015+）→ 其中 261 篇具有 arXiv ID → **254 已转换** |

<a id="things-to-know"></a>

### 需要了解的内容
- **摘要覆盖度依赖于年份**：在2015之前的论文大多在Anthology中没有摘要（2020–24：37,086/40,411篇有摘要；<2000：477/16,288篇有摘要）。仅标题的论文仍然被索引，标记为`has_abstract=False`。
- **arXiv的覆盖范围仅为26%**（通过Semantic Scholar 261/1,000 `externalIds.ArXiv`）。因此，在 4 篇 Anthology 论文中，大约有1篇论文可以获取LaTeX的全文。这是提案承诺要报告的“具有可用全文的论文比例”。选项：接受现状，或为其余论文添加PDF备用方案（例如GROBID）。
- LaTeX → 文本：254/261 已转换（6 太短，1 仅PDF）。每篇论文的中位数为 3,910 个单词和 7.5 个图注。段落中残留的LaTeX为 2.6%（之前为 26.6%，在将内联数学公式转换为文本后）。引用变为 `<cit.>`，参考文献 `<ref>`，显示数学公式 `[EQUATION]`。零参数 `\newcommand` 宏被展开。
- QASPER：15% 个具有证据支持的问题引用了 **表格/图表**（`FLOAT SELECTED`），因此图注必须作为独立的块。
- LitSearch 是针对 **其自身的语料库**（`litsearch_corpus` 索引）进行评估的，而不是Anthology索引。

<a id="2-chunking-study-03_chunking_experimentpy"></a>

## 2. 分块研究（`03_chunking_experiment.py`）

设置：使用QASPER问题及其标注证据（开发集 879, 测试集 1,278），在问题所属的论文中进行检索，用排名靠前的片段填充固定的LLM上下文预算，并测量标注证据文本的覆盖比例。在相等的**token预算**下进行比较，可以防止大块内容仅因体积大而获胜。

稠密检索，覆盖 @1024-token预算：

| 策略 | 平均token数 | 开发集 | 测试集 |
|---|---|---|---|
| fixed-512 / overlap 128（≈提案的 "~300 tok + overlap") | 332 | 0.386 | 0.411 |
| fixed-256 / overlap 64 | 206 | 0.495 | 0.501 |
| 段落，无标题 | 94 | 0.605 | 0.615 |
| section-256, 标题计入预算 | 163 | 0.554 | — |
| section-256 + 1-段落重叠 | 171 | 0.543 | — |
| **section-192, 标题仅在嵌入中（所选）** | 118 | 0.586 | **0.633** |
| section-256, 标题仅在嵌入中 | 143 | 0.592 | 0.608 |
| section-320, 无标题 | 164 | 0.570 | 0.590 |

完整数据（512/1024/2048 预算，稠密 / BM25 / 混合RRF）：`data/processed/chunking_results_*.json`。

**发现**
1. 结构感知的片段在固定token窗口上表现更优，**提升 +13 到 +22 个百分点**。
2. 更小更好：100–150平均token数是最佳范围，且质量在≥320 时下降。短片段浪费较少LLM上下文预算在无关文本上。
3. 一旦片段尊重段落边界，重叠不会带来帮助。
4. “标题 | 段落”标题有助于嵌入，但不应发送给LLM（它浪费预算）。
5. BM25 / 混合RRF在单篇论文内**没有帮助**；仅稠密检索最佳。混合方法仍需测试跨论文搜索（LitSearch）。

**所选策略：`section-192-hdremb`。** 将同一节的连续段落打包，直到达到192个token，绝不跨越节。过长的段落会被分窗处理。每条图表说明都是一个独立片段。不重叠。嵌入`"{title} | {section}\n" + body`，仅发送`body`给LLM。前三个策略在2–3分之间（噪声范围）；此策略在测试集上表现最佳，且其标题有助于跨论文区分。

→ 这会改变提案中的 "~300-token 段落重叠"。我们应该更新报告文本。

<a id="3-vector-db-04_build_vectordbpy"></a>

## 3. 向量数据库 (`04_build_vectordb.py`)

FAISS `IndexFlatIP`（精确搜索；在这个规模下足够快）+ `meta.parquet`（行 i ↔ 向量 i）+ `config.json`，在 `data/vectordb/<name>/` 中。

| 索引 | 向量 | 单位 | 使用 |
|---|---|---|---|
| `anthology_abstracts` | 136,547 | 标题 + 摘要 | 应用层 1（路由器：仅摘要回答） |
| `arxiv_fulltext` | 13,183 | 分节-192 段的 254 试点论文 | 应用层 2（按需全文） |
| `qasper_fulltext` | 77,494 | 分节-192 段，所有 1,585 论文（`split` 列） | QASPER 评估 |
| `litsearch_corpus` | 64,183 | 标题 + 摘要 | LitSearch 评估 |

在 RTX 5060 Ti（fp16）上的构建时间：Anthology 466 秒，LitSearch 277 秒，QASPER 97 秒。

**LitSearch 上的稠密基线**（`08_eval_litsearch.py`）：Recall@5 **0.507**，Recall@20 **0.665**，nDCG@10 **0.449**
（inline_acl 0.432 / inline_nonacl 0.464 / manual_acl 0.548 / manual_iclr 0.637 R@5）。这是系统（2）–（4）需要超越的基线。

冒烟测试：`python scripts/05_query.py anthology_abstracts "faithfulness evaluation in long-document summarization"`。

<a id="4-on-demand-full-text-researchpilotfulltextpy"></a>

## 4. 按需全文（`researchpilot/fulltext.py`）

我们不批量下载约 35K arXiv 源（约 30 小时，arXiv 每次请求间隔 3 秒）。按照提案，当代理选择论文时才会获取全文：

```python
from researchpilot.fulltext import FullTextStore
store = FullTextStore()                      # wraps data/vectordb/arxiv_fulltext
store.ensure("2020.acl-main.703")            # 'ok' | 'no_arxiv' | 'no_latex' | 'too_short' | 'network_error:...'
store.search("Which pre-training objectives are compared?", anthology_ids=["2020.acl-main.703"], k=5)
```

- arXiv ID 查询：使用 Semantic Scholar `ACL:<id>`，当 Semantic Scholar 不可用时，回退到 arXiv API 的精确标题搜索。未认证的 S2 池经常受到速率限制（HTTP 429）；如果你有密钥，请设置 `S2_API_KEY`。
- 论文的首次获取需要约 15 秒；之后从索引中提供。失败情况缓存到 `status.json`（网络错误不缓存，因此可以重试）。
- 它使用与离线脚本相同的转换器和分块器，因此分块是相同的。
- 如果 `ensure` 不是 `ok`，则从摘要（`anthology_abstracts`）回答。

<a id="5-router-labels-09_router_labelspy--dataprocessedrouter_labelscsv"></a>

## 5. 路由标签（`09_router_labels.py` → `data/processed/router_labels.csv`）

每条 QASPER 问题一行（5,049），官方划分保持不变。标签来自第一个标注者；当所有标注者都暗示相同的路线时，`annotator_agree` 为 True。

| route | meaning | train | dev | test |
|---|---|---|---|---|
| `single` | 1 证据段落 | 1,433 | 587 | 841 |
| `multi` | ≥2 证据段落 | 805 | 296 | 438 |
| `none` | 无答案 | 272 | 95 | 139 |
| `direct` | 有答案，但未引用证据 | 83 | 27 | 33 |

其他列：`needs_fulltext`（87.1% 为真：证据不在摘要中），`answer_type`（提取式 2,576 / 概括式 1,245 / 是/否 722 / 无 506），`n_evidence`，`has_float_ev`。

- **多段证据题占比的是 35.0%，而不是提案中引用的 55.5%。** 这个数字可能是在标注者之间统计或以其他方式计算的。在报告中引用前请先核实。
- `direct` 只有 2.8%，因此类别非常不平衡（正如提案所预期的那样）。使用类别权重和按类别指标，或将 `direct` 合并到 `single` 中。
- 标注者仅在多标注问题中对路线达成 60.1% 的共识，这限制了任何路由器能取得的最高评分。

<a id="6-hierarchical-full-text-corpus-10679-most-cited-ai-papers"></a>

## 6. 分层全文语料库：10,679 最常被引用的 AI 论文

课程要求：至少 10,000 篇论文。对于分层检索，每篇论文也需要全文，因此在第 1 层找到的论文始终可以打开到第 2 层。选择依据是 **引用次数**，领域为 **仅 AI**。

| 来源 | 论文 | 如何选择 | 全文来源 |
|---|---|---|---|
| `ai_top_cited`（`10_build_ai_corpus.py`） | 787 | OpenAlex 在子领域 *Artificial Intelligence*（1702） + *Computer Vision & Pattern Recognition*（1707）中工作，有 arXiv 版本，按 `cited_by_count`（129,949 … ~3,000）排序 | arXiv LaTeX（与 §1 使用相同的转换器） |
| `acl_pilot` | 254 | Anthology arXiv 试点 | arXiv LaTeX |
| `litsearch_s2orc`（`12_litsearch_fulltext.py`） | 9,638 | LitSearch 语料库（ACL Anthology + ICLR），按 Semantic Scholar 引用次数排序（176,652 … 72） | S2ORC/GROBID 文本随 LitSearch 一起提供 |
| **总计（按标题去重，优先使用 LaTeX）** | **10,679** | 中位数 162 引用次数，1966–2026 | |

索引大小：`papers_abstracts` 10,679 向量（标题 + 摘要；对于没有摘要的 247 篇论文，使用第一段）。`papers_fulltext` **739,151 块**（约 69 个/篇），存储为 float16（1.14 GB）。fp16 在 8 测试查询上给出了与 fp32 相同的前 20 结果。

**元数据**（`13_enrich_metadata.py`，写入到两个 `meta.parquet` 文件中，无需重新嵌入，也写入到 `papers.jsonl.gz` 中，由 `14_export_papers.py` 处理）：

| 字段 | 覆盖范围 | 来源 |
|---|---|---|
| `anthology_id`, `anthology_url` | 7,707 篇论文（7,411 LitSearch，254 pilot，42 top-cited） | Semantic Scholar `externalIds.ACL`（7,417）；精确标题 + 年份匹配（36） |
| `authors` | 99.9% | OpenAlex（top-cited），Anthology bib（pilot），Semantic Scholar（LitSearch：S2ORC 前言中的姓名部分被移除） |
| `publication_date` | 99.9% 精确到天 | Semantic Scholar；若无则回退到年份 |
| `cited_by_count` | 100% | OpenAlex 用于 `ai_top_cited`，Semantic Scholar 用于其他情况（`citation_source`）；两者并不完全可比 |
| `venue_short`, `field`, `tags` | 100% | 从 Anthology ID（例如 `P19-…` → ACL，`2020.emnlp-…` → EMNLP）或会议名称；`field` = NLP / 机器学习（ICLR）/ OpenAlex 子领域；`tags` 在已知时添加 OpenAlex 主题 |

210 S2ORC 论文的标题为空；现在从 Anthology / S2 填充标题。其摘要向量在构建时未包含标题（未重新嵌入）。
6,036 Anthology BibTeX 条目没有 URL，因此 `anthology_papers.jsonl` 使用其 bibkey 作为 `anthology_id`（例如 `cho-etal-2014-learning`）；这些不是有效链接，也从未用于 `anthology_url`。

**过程中发生了什么（报告中值得写一句话）**
- 不使用API密钥的OpenAlex仅允许基于页面的分页（≤10,000个结果每查询），因此我们按引用带进行分页。对`type:article|preprint`进行过滤时，静默地丢弃了前半部分的顶级论文（Transformer、GPT-3、YOLO属于`conference-paper`）。
- `export.arxiv.org/src`在圆整的MiB大小处截断文件，因此我们使用`arxiv.org/src`，并使用≥3秒的间隔。
- **arXiv在约800篇论文后返回HTTP 403。** 我们停止了操作，没有尝试绕过该问题。其余语料库来自LitSearch的S2ORC全文，这些内容已经下载。
- S2ORC文本清洗：去除作者/隶属信息的前导内容（块中不含姓名或电子邮件；0/400审核的论文保留了电子邮件）。在切割参考文献前，先提取图注（GROBID将图注放在参考文献之后）。在任何出现的位置移除参考文献段落。残留的参考文献样段落：0.23%（400-论文审核）。93%篇论文解析为≥3个章节和≥1,000个单词。
- arXiv来源的成功率：96%个下载成功转换（其余为PDF-only，例如*Adam*，我们则通过S2ORC获取）。

<a id="7-open-items"></a>

## 7. 未完成事项
- 手动审核50篇转换后的论文（提案承诺）。试点列表在`data/processed/arxiv_conversion_report.csv`中。
- 添加BM25 + 跨编码器重排序器，并在LitSearch上重新评估。
- `data/`大约为6 GB（主要是`litsearch/corpus_clean.jsonl`全文论文和提取的arXiv压缩包）。它不在git中。预构建的`data/vectordb/` + `anthology_papers.jsonl`在GitHub发布 `data-v1`（参见README → 设置）。
