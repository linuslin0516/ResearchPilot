[English](PROJECT_HISTORY.md) | [简体中文](PROJECT_HISTORY.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="researchpilot--adaptive-agentic-rag-over-ai-research-papers"></a>

# ResearchPilot — 基于AI研究论文的自适应代理RAG

CS 6120 NLP最终项目（Yen-Wei Lin, Chen-Yen Wu, Zhenyu Wang）。
此仓库包含**数据 + 向量数据库**管道，一个固定的两阶段RAG演示，以及在此分支上的新**传统混合 / 自适应 V2**实现。[当前架构、CLI和可选的摘要-稠密切换](RAG_V2_DESIGN.zh-CN.md) ([中文](RAG_V2_DESIGN.zh-CN.md))。全文稠密和标题/摘要 BM25是必需的；摘要稠密默认关闭。之前的模式仍可用于比较。此分支不是生产部署或完成的质量基准。

详细信息、数字以及每项数据决策背后的原因都在 **[DATA.md](DATA.zh-CN.md)** 中。

最新RAG比较：[36 配对问题，前后答案质量和响应时间](../experiments/rag-v2-36-paired-2026-12-05/README.md)。用户要求提前停止；总结 72 新答案；详细回复和评审仍保留在本地。这不是一个完成的 50-问题基准。

本地GPU模型服务可在 **[deployment/local-llm](../local-llm/README.zh-CN.md)** 中获得，包括可重复安装、Qwen/Llama/DeepSeek切换、英文API客户端以及[完整的部署日志](../local-llm/DEPLOYMENT_LOG_2026-12-04.zh-CN.md)。模型权重、凭证和原始运行日志未包含在Git中。固定的Qwen RAG演示和可点击的证据引用已通过 [RTX 3080 的基本实时验收](RAG_ACCEPTANCE_2026-12-04.zh-CN.md)；正式的答案质量评估仍待进行。

<a id="status"></a>

## 状态

| 部分 | 状态 |
|---|---|
| **分层全文语料库：10,679 最具引用量的 AI 论文，每篇论文包含摘要 + 全文** | ✅ 已完成：全文向量（`papers_fulltext`）、摘要向量（`papers_abstracts`）、原始数据集（`papers.jsonl.gz`） |
| 每个片段的论文元数据（标题、作者、发表日期、会议、标签、引用、Anthology 链接）+ 日期 / 引用过滤器 | ✅ 已完成 |
| ACL Anthology 元数据 + 摘要（136,547 篇论文，仅摘要，广泛搜索） | ✅ 已完成 |
| QASPER + LitSearch 已下载 | ✅ 已完成 |
| 由实验选择的分块策略 | ✅ 已完成（`section-192-hdremb`） |
| 任何 Anthology 论文的按需全文（arXiv LaTeX） | ✅ 已完成（`researchpilot/fulltext.py`） |
| 从 QASPER 获取的路由训练标签 | ✅ 已完成（`data/processed/router_labels.csv`） |
| 在 LitSearch 上的稠密检索基线 | ✅ R@5 0.507 / R@20 0.665 / nDCG@10 0.449 |
| 固定两阶段检索 + 本地 Qwen 生成器 + 可点击证据 UI | ✅ 基础实时验收；[结果和限制](RAG_ACCEPTANCE_2026-12-04.zh-CN.md) |
| 传统混合召回和有界的 Adaptive V2, 可选摘要稠密 | 在此分支中实现；[架构和限制](RAG_V2_DESIGN.zh-CN.md)，[验收](RAG_V2_ACCEPTANCE_2026-12-05.md) |
| 路由训练、保留集质量评估、生产部署 | 待定（[交接](#handoff-whats-next)）；历史路线图下方不得视为 V2 验收 |

<a id="setup"></a>

## 设置

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu128   # or the CPU build
pip install -r requirements.txt
```

修正后的应用语料库通过 Git LFS 跟踪，位于
[`data/releases/data-v2-titlefix-1606-09375-v1`](../../data/releases/data-v2-titlefix-1606-09375-v1)。
使用下方的 [选择 data-v2 语料库](#select-the-data-v2-corpus) 进行提取。
解压后的运行时索引文件仍保留在 Git 之外。旧的评估资产可单独获取：

```bash
mkdir -p data/processed data/vectordb
git lfs install
git lfs pull --include="data/releases/data-v2-titlefix-1606-09375-v1/**"
# data-v1: Anthology abstracts + QASPER/LitSearch eval indexes (~670 MB)
gh release download data-v1 -R linuslin0516/ResearchPilot -D data
tar -xzf data/vectordb.tar.gz -C data && rm data/vectordb.tar.gz
gunzip -c data/anthology_papers.jsonl.gz > data/processed/anthology_papers.jsonl && rm data/anthology_papers.jsonl.gz
```

内存：`papers_fulltext` 需要约 1.4 GB（向量以 float16 存储），所有内容一起约 3 GB。

原始数据（QASPER JSON、LitSearch、arXiv 源）仅在评估或重建时需要：`python scripts/02_download_benchmarks.py`。完整重建顺序：`01` → `02` → `04 --only anthology_abstracts,litsearch_corpus,qasper_fulltext` → `10 candidates` / `10 fetch` → `12 citations` / `12 convert` → `04 --only papers_abstracts,papers_fulltext` → `13 --patch` → `14` → `09`。

<a id="using-the-vector-db"></a>

## 使用向量数据库

<a id="hierarchical-retrieval-main-corpus"></a>

### 分层检索（主语料库）

```python
from researchpilot.hierarchical import HierarchicalIndex
hx = HierarchicalIndex()
hx.search_papers("hallucination in abstractive summarization", n=5)      # level 1: which papers
hx.search("Which methods reduce hallucination in summarization?", n_papers=5, k=8)   # level 2: passages inside them

# filter by publication date / citation count / venue, and optionally sort the top n by citations or date
hx.search_papers("retrieval-augmented generation", n=10, min_year=2020, min_citations=100, sort_by="cited_by_count")
hx.search("How is dependency parsing evaluated?", n_papers=5, k=8, venues=["ACL", "EMNLP"], max_year=2015)
```

每个结果行（论文和片段）都包含论文的 `title`、`authors`、`publication_date`、`year`、`venue_short`、`tags`、`cited_by_count` 和 `anthology_url`，因此生成器可以引用 "Author et al. (year)"，UI 可以链接到论文。

Shell：`python -m researchpilot.hierarchical "your question"`。

<a id="any-single-index"></a>

### 任意单个索引

每个索引都是 `data/vectordb/<name>/{index.faiss, meta.parquet, config.json}`；`meta.parquet` 的第 *i* 行是向量 *i*。

```python
import json, faiss, pandas as pd
from sentence_transformers import SentenceTransformer

d = "data/vectordb/papers_abstracts"
cfg = json.load(open(f"{d}/config.json"))
index, meta = faiss.read_index(f"{d}/index.faiss"), pd.read_parquet(f"{d}/meta.parquet")
model = SentenceTransformer(cfg["model"])                     # BAAI/bge-base-en-v1.5
q = model.encode([cfg["query_prefix"] + "contrastive image-text pretraining"],
                 normalize_embeddings=True)                   # the query prefix is REQUIRED for BGE
scores, ids = index.search(q, 20)
print(meta.iloc[ids[0]][["paper_id", "title", "year", "cited_by_count"]])
```

| 索引 | 向量 | 单位 | 用途 |
|---|---|---|---|
| **`papers_abstracts`** | 10,679 | 标题 + 摘要，每篇论文一个 | **App, level 1** |
| **`papers_fulltext`** | 739,151 | 同一 10,679 论文的 section-192 分块（fp16） | **App, level 2** |
| `anthology_abstracts` | 136,547 | 标题 + 摘要（仅标题用于 38% 旧论文） | 广泛的Anthology搜索（大多数无全文） |
| `arxiv_fulltext` | 13,232+（按需增长） | 分块 | 按需获取Anthology论文的全文 |
| `qasper_fulltext` | 77,494 | 分块，`split` 列 = train/dev/test | QASPER评估 |
| `litsearch_corpus` | 64,183 | 标题 + 摘要 | LitSearch评估 |

`papers_*` 通过 `paper_id` 连接：一个arXiv ID（例如 `1706.03762`）或 `s2:<corpusid>` 用于LitSearch论文。
**语料库的三个部分**（同 10,679 篇论文，同 `paper_id`）：

| 部分 | 来源 | 内容 |
|---|---|---|
| 全文嵌入 | `data/vectordb/papers_fulltext` | 739,151 段落向量；`meta.parquet` = 段落文本 + 小节 + 所有论文元数据 |
| 摘要嵌入 | `data/vectordb/papers_abstracts` | 10,679 向量（标题 + 摘要）；`meta.parquet` = 论文元数据 + 摘要 |
| 原始数据集 | `data/processed/papers.jsonl.gz` (128 MB) | 每篇论文一行 JSON：元数据、摘要、`full_text` 小节/段落、图表与表格说明 |

论文元数据：`title`，`authors`（99.9%），`publication_date`（99.9%，`YYYY-MM-DD`，或仅年份，若无确切日期），`year`，`venue`，`venue_short`（ACL / EMNLP / ICLR / NeurIPS …），`field` + `tags`，`cited_by_count`（+ `citation_source`：OpenAlex 或 Semantic Scholar），`anthology_id` / `anthology_url`（7,707 篇论文）。

<a id="decisions-that-affect-your-part"></a>

## 影响你部分的决策

1. **data-v2语料库涵盖10,679篇论文**，摘要和全文索引通过`paper_id`连接。参见DATA.md §6.
2. **块使用`section-192-hdremb`。** 连续段落保持在同一个节内，图和表的说明作为单独的块，长段落则进行窗口化处理。QASPER研究记录了0.63标注证据覆盖率与0.41在相同上下文预算下的固定窗口情况。
3. 保持证据正文等于`meta.text`。标题、节和每条答案的引用ID可以分别格式化，并计入提示预算。保留稳定的`chunk_id`以确保溯源性。
4. 旧版ACL Anthology缓存具有部分arXiv覆盖。避免批量下载arXiv。data-v2语料库已经为其限定范围的论文提供了全文。
5. **在`litsearch_corpus`上评估官方LitSearch。** data-v2应用语料库包括来自LitSearch S2ORC的9,638篇论文，官方基准使用Semantic Scholar ID。
6. 稠密检索仍然是现有论文内的基准。在共享评估设置下，比较混合召回和重排序在固定语料库上的表现。
7. QASPER多段证据题占比为**35%**，在记录的标注规则下。在引用前请检查来源和定义。

<a id="handoff-whats-next"></a>

## 交接：下一步

选择一个项目，将其标注你的名字，打开一个分支 / PR。

| # | 任务 | 输入就绪 | 备注 |
|---|---|---|---|
| 1 | **混合检索**：BM25 + 稠密检索，RRF 融合，交叉编码器重排序（例如 `BAAI/bge-reranker-base`） | 所有索引；`scripts/08_eval_litsearch.py` 作为评估模板 | 在 LitSearch 上报告 R@5/R@20/nDCG@10，并与上述稠密检索基线进行对比。同时按出版年份（提案）进行细分 |
| 2 | **生成器**：通过 vLLM 在 NEU Explorer HPC 上运行 7–8B 指令模型（Qwen / Llama） | 分块 `text` + `chunk_id` 用于引用 | 提示必须强制每个主张都引用，并允许“无法回答” |
| 3 | **路由器**：TF-IDF + 逻辑回归 vs 一个提示的 LLM | `data/processed/router_labels.csv`（训练/开发/测试） | 非常不平衡（`direct` 2.8%）：类权重，按类 F1. `needs_fulltext` → 等级 1 vs 等级 2 |
| 4 | **多跳循环**：分解 → 每个子问题检索 → 检查覆盖范围 → 重新查询（最多 3 轮） | `HierarchicalIndex` | 记录 LLM 调用 + 每个查询的延迟（提案指标） |
| 5 | **评估框架**：上述 4 系统（仅 LLM / BM25 RAG / 混合+重排序 / 混合+路由器） | QASPER 官方评估器在 `data/raw/qasper/`（来自测试 tarball）；LitSearch 脚本 | 回答 F1、证据 F1、无法回答检测、引用精确度（LLM 判定 + 100 手动检查） |
| 6 | **应用**：FastAPI + 可点击引用的 Web UI，Cloud Run（最小实例 0） | `HierarchicalIndex` | 索引约 3 GB RAM：根据 Cloud Run 实例进行配置，或从 HPC 提供检索。预算警报在 $10/$25/$40 |
| 7 | **从数据部分报告项目** | DATA.md，`data/processed/*` | 手动审核 50 转换的论文（LaTeX 和 S2ORC）；更新分块段落；描述语料库选择（§6） |

<a id="repo-layout"></a>

## 仓库布局

```
scripts/01_parse_anthology.py        Anthology BibTeX -> data/processed/anthology_papers.jsonl
scripts/02_download_benchmarks.py    QASPER v0.3, LitSearch
scripts/03_chunking_experiment.py    chunkers + the chunking study (also imported as a library)
scripts/04_build_vectordb.py         builds all FAISS indexes
scripts/05_query.py                  CLI smoke test for any index
scripts/06_fetch_arxiv_source.py     Anthology -> arXiv ID -> LaTeX source (pilot)
scripts/07_latex_to_json.py          LaTeX -> QASPER-style JSON (sections, paragraphs, captions)
scripts/08_eval_litsearch.py         dense baseline on LitSearch
scripts/09_router_labels.py          router labels from QASPER
scripts/10_build_ai_corpus.py        top-cited AI papers (OpenAlex) -> arXiv LaTeX full text
scripts/11_finalize_after_fetch.py   waits for 10, then builds the papers_* indexes
scripts/12_litsearch_fulltext.py     top-cited LitSearch papers (S2 citations) -> cleaned S2ORC full text
scripts/13_enrich_metadata.py        Anthology IDs, authors, dates, venues, tags -> copied onto every chunk
scripts/14_export_papers.py          raw dataset export -> data/processed/papers.jsonl.gz
researchpilot/hierarchical.py        two-level retrieval over papers_abstracts -> papers_fulltext
researchpilot/fulltext.py            on-demand full text for Anthology papers
data/processed/*.json|csv            experiment results, labels, citation counts (small files are committed)
```

<a id="fixed-two-stage-rag-demo"></a>

### 固定两阶段 RAG 演示

[中文架构与验收说明](RAG_ARCHITECTURE.zh-CN.md) · [英文架构与验证指南](RAG_ARCHITECTURE.en.md)

恢复上述 `data-v1` 索引，安装仓库依赖项和
`streamlit`，然后使用本地模型服务指南启动 Qwen 配置文件。
从仓库根目录运行：

```text
python -m streamlit run rag_app.py --server.address 127.0.0.1
```

演示默认使用同一台机器上的Qwen服务。设置 `LLM_BASE_URL`，
`LLM_MODEL`，如果需要，设置 `LLM_API_KEY` 到进程环境。
选择仅摘要模式或缓存全文模式，可选输入ACL Anthology
ID，并点击答案引用以查看提供给Qwen的确切证据。
全文模式会读取现有的索引，而不会下载更多论文。

界面现在默认为 **传统RAG**（正文稠密检索 + 标题/摘要 BM25），
同时也提供 **自适应 V2**，并带有证据/答案的检查限制。
**包含摘要语义搜索** 默认为未勾选状态。旧版摘要优先模式仍明确标注。
使用 `RAG_INDEX_ROOT`、`RAG_K1`、`RAG_K2`，并可选使用 `RAG_FULLTEXT_DIRECTORY` 来选择语料库和正文索引。
`RAG_ABSTRACT_THRESHOLD` 适用于旧版自适应模式。查看 [当前架构](RAG_V2_DESIGN.zh-CN.md) 了解限制和评估注意事项。

<a id="select-the-data-v2-corpus"></a>

### 选择 data-v2 语料库

在 `Michael` 分支上，仅跟踪 **标题修正** 的数据库存档，
位于 [data/releases/data-v2-titlefix-1606-09375-v1](../../data/releases/data-v2-titlefix-1606-09375-v1)，
使用 Git LFS。该目录包含修正后的摘要、fulltext-192, fulltext-384 和修正后的原始语料库，以及校验和和报告。
历史原始数据仍保留在 Git 历史记录和原始 GitHub 发布中。在检出数据前，请安装
[Git LFS](https://git-lfs.com/)，然后从仓库根目录运行：

```bash
git lfs install
git lfs pull --include="data/releases/data-v2-titlefix-1606-09375-v1/**"
cd data/releases/data-v2-titlefix-1606-09375-v1
sha256sum -c SHA256SUMS.txt
cd ../../..
# Use a fresh directory; the app expects these two index folder names.
mkdir -p data/vectordb/titlefix192
tar -xzf data/releases/data-v2-titlefix-1606-09375-v1/papers_abstracts_titlefix_v1.tar.gz -C data/vectordb/titlefix192
tar -xzf data/releases/data-v2-titlefix-1606-09375-v1/papers_fulltext_192_titlefix_v1.tar.gz -C data/vectordb/titlefix192
mv data/vectordb/titlefix192/papers_abstracts_titlefix_v1 data/vectordb/titlefix192/papers_abstracts
mv data/vectordb/titlefix192/papers_fulltext_192_titlefix_v1 data/vectordb/titlefix192/papers_fulltext
```

这些存档与 [修正发布](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2-titlefix-1606-09375-v1) 相匹配。
要使用 384，请在另一个干净的根目录中重复提取操作，使用修正后的 384 存档，
将其提取后的文件夹重命名为 `papers_fulltext`，并将其与相同的修正摘要配对。
查看 [修复/版本指南](EMBEDDING_TITLEFIX_1606_09375.zh-CN.md)。下载存档不会切换正在运行的应用。

传统、自适应 V2 和旧版模式支持 **data-v2 192 或 384**
语料库。如上所示提取 `papers_abstracts` 和 `papers_fulltext`。在应用中选择 **data-v2**，并将索引根目录设置为 `data/vectordb/titlefix192`，或使用：

```text
python scripts/traditional_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
python scripts/adaptive_v2_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
python scripts/adaptive_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
python scripts/adaptive_hybrid_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
```

`RAG_DATASET=data-v2` 设置论文检索模式的选择。旧版默认值仍为 `data-v1`，原始基线使用其自身的 v1 索引。使用 data-v2 时，段落和摘要通过 `paper_id` 进行匹配。应用会显示确切的证据文本，并使用 ACL Anthology、arXiv 或 Semantic Scholar 标识符来链接论文。在可用的情况下，还会显示作者和出版日期。通过 `--fulltext-directory` 或 `RAG_FULLTEXT_DIRECTORY` 选择单独的 384 索引；不要覆盖 192 或混合校正/原始快照。

<a id="run-rag-workflows-from-the-command-line"></a>

### 从命令行运行 RAG 工作流

启动与网页应用相同的本地 Qwen 服务器，然后从仓库根目录运行：

```text
python scripts/traditional_rag.py "What limitations of ROUGE are discussed?"
python scripts/adaptive_v2_rag.py "What limitations of ROUGE are discussed?"
python scripts/adaptive_v2_rag.py "What limitations of ROUGE are discussed?" --abstract-dense
python scripts/traditional_rag.py "What limitations of ROUGE are discussed?" --baseline
python scripts/adaptive_rag.py "What limitations of ROUGE are discussed?"
python scripts/adaptive_hybrid_rag.py "What limitations of ROUGE are discussed?"
```

所有命令返回包含答案、引用段落、源网址、证据 token计数和检索细节的 JSON。使用 `--baseline abstract` 运行仅摘要的固定基线变体。这些脚本接受 `--paper-id`、`--compare` 和 `--index-root`。重排序工作流还接受 `--k1` 和 `--k2`；两个自适应脚本都接受 `--abstract-threshold`。

自适应混合 RAG 结合 BM25 和 BGE 摘要排名，在相同的全文回填和重排序阶段之前进行倒数排名融合。
