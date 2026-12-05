[English](EMBEDDING_TITLEFIX_1606_09375.md) | [简体中文](EMBEDDING_TITLEFIX_1606_09375.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="embedding-title-repair-arxiv160609375"></a>

# 嵌入标题修复：arXiv:1606.09375

某篇 data-v2 论文的标题包含 30,931 个字符，其中包括无关标题文本和论文内容的复制。因此，BGE 的 512-token 截断丢弃了有用的段落内容。此次发布在单独的 192, 384 和摘要索引中修正了该标题，仅重新计算受影响的 94 向量。

验证后的标题：**图上的卷积神经网络与快速局部谱滤波**。来源：[arXiv 元数据](https://arxiv.org/abs/1606.09375)，[arXiv HTML](https://arxiv.org/html/1606.09375v3)。原始摘要和章节结构与这些来源一致。此补丁仅更改标题和嵌入标题，不是对整个语料库的通用清理操作。

<a id="versions-and-downloads"></a>

## 版本和下载

在 `Michael` 分支上，修正后的资源也直接跟踪在
[`data/releases/data-v2-titlefix-1606-09375-v1`](../../data/releases/data-v2-titlefix-1606-09375-v1) 下。
运行 `git lfs pull --include="data/releases/data-v2-titlefix-1606-09375-v1/**"` 下载四个压缩文件。
当前分支的 `data/releases` 目录中仅包含修复后的版本；
历史原始版本仍可通过下方的 Releases 和 Git 历史记录访问。

| 版本 | 内容 | 预期用途 |
| --- | --- | --- |
| [data-v2](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2) | 原始 192 索引、原始摘要和原始语料库 | 保留历史基准；保持不变 |
| [data-v2-section384-original-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2-section384-original-v1) | `papers_fulltext_384_original_v1.tar.gz` | 原始 384 对应版本；保留已知的标题异常 |
| [data-v2-titlefix-1606-09375-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2-titlefix-1606-09375-v1) | 三个 `*_titlefix_v1.tar.gz` 索引和 `papers_titlefix_1606_09375.jsonl.gz` | 同步校正的 192/384 比较和校正的摘要 |

如需进行校正后的比较，请使用 **两个校正后的全文索引和校正后的摘要**。不要将校正后的 384 索引与原始 192 索引进行比较。之前发布的实验得分描述的是原始版本；此次修复并未重新运行或重新标记这些实验。

下载资源并验证 `SHA256SUMS.txt` 后再解压。每个压缩包都有一个唯一的顶层文件夹，因此原始索引和修复后的索引可以共存。将所有三个修复后的压缩包解压到同一个目录，并将修正后的语料库放在这些文件夹旁边。元数据和向量行顺序保持对齐。加载 FAISS 时明确选择所需的索引目录；此版本不会切换正在运行的应用程序的索引，也不会修改其 LLM 服务。

<a id="scope-and-validation"></a>

## 范围和验证

| 索引 | 总向量数 | 重新计算 | 目标输入超过 512 tokens 的数量：修复前 → 后 | 修复后最长目标输入 |
| --- | ---: | ---: | ---: | ---: |
| 摘要 | 10,679 | 1 | 1 → 0 | 178 tokens |
| 全文 192 | 739,151 | 58 | 58 → 0 | 355 tokens |
| 全文 384 | 419,133 | 35 | 35 → 0 | 411 tokens |

- 所有 10,679 论文仍然存在。没有行、块 ID、跨度、章节、作者、日期、年份或来源字段被更改。
- 目标论文的 9 条图表说明保留其文本和边界。它们的共享标题前缀已更正，因此受影响的向量被包含在 58/35 计数中。不包含长标题拆分或一般截断策略的更改。
- 原始 384 语料库中其他 1,115 超限输入保持不变（1,150 原始超限输入减去本论文的 35）。其他论文的标题截断仍然是一个独立问题。
- 原始输入文件保留其 SHA-256 哈希值。所有受影响行之外的向量编码在字节上完全相同，写入和重新加载 FAISS 后再次验证。
- 持久化元数据按列进行检查；差异仅限于目标标题和表头。更正后的原始语料库仅在恰好一篇论文的 `title` 方面有所不同；所有其他解压行在字节上完全相同。
- BGE 保持 `BAAI/bge-base-en-v1.5`，CUDA 浮点 16, 归一化 768 维度嵌入和 512-token 输入。全文存储保持 FAISS fp16 标量量化；摘要保持浮点 32 `IndexFlatIP`。
- 查询冒烟测试：“如何通过快速局部谱滤波器在图上实现卷积神经网络？” 更正后的论文在所有三个索引中均排名第一。这是一个冒烟测试，而不是检索基准。
- 本地修复和验证大约花费了 43 秒，包括语料库重写和文件 I/O。这不是完整的语料库嵌入运行时间。

每个修复后的存档包含 `replacement_vectors.npz`（仅受影响行号和替换嵌入）和 `repair_report.json`。顶层发布报告记录哈希值、行 ID、token 数和查询命中。原始工件仍然可单独获取；没有 data-v2 资产被覆盖。

<a id="reproduce"></a>

## 重现

使用包含 FAISS、PyArrow、NumPy、PyTorch 和 SentenceTransformers 的环境。提供原始工件和 384 构建，在与项目相同的源根布局下进行：

```text
data/raw/section384/papers.jsonl.gz
data/raw/section384/baseline/papers_abstracts/{index.faiss,meta.parquet,config.json}
data/raw/section384/baseline/papers_fulltext/{index.faiss,meta.parquet,config.json}
data/vectordb/papers_fulltext_384/{index.faiss,meta.parquet,config.json,...}
```

```powershell
python scripts/repair_embedding_title.py --source-root PATH_TO_ORIGINAL_PROJECT
python scripts/package_embedding_titlefix.py --source-root PATH_TO_ORIGINAL_PROJECT
```

修复脚本需要CUDA，拒绝覆盖其输出目录，并且不写入源索引。仅对受影响的论文进行编码。打包过程通过源文件哈希验证归档成员，并独立检查持久化的原始语料库差异。
