[English](RAG_ARCHITECTURE.en.md) | [简体中文](RAG_ARCHITECTURE.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="researchpilot-rag-historical-v1-architecture-and-implementation"></a>

# ResearchPilot 基础 RAG：V1 历史架构与实现

[English version](RAG_ARCHITECTURE.en.md)

> 2026-12-05 更新：本分支的 Traditional 已改为正文 dense＋BM25 混合召回，并新增 Adaptive V2；摘要 dense 默认关闭、由用户选择。当前架构、实现、开关及流程图见 [Traditional Hybrid 与 Adaptive V2](RAG_V2_DESIGN.zh-CN.md)。下文保留 V1 历史说明，Traditional 的旧图对应 `traditional-v1`，不是当前 `traditional` 入口。

第一版在 RTX 3080 主机上使用两级向量检索。先从 ACL Anthology 找论文，再到已有正文索引找段落。自托管的千问依据选中的证据生成回答，用户可以点击引用看模型实际收到的原文。

> 三种对照模式均支持 data-v2 的 10,679 篇论文和 192-token 正文索引。页面选择 **data-v2**，或在脚本中传入 `--dataset data-v2`。请参阅 [data-v2 接入说明](PROJECT_HISTORY.zh-CN.md#select-the-data-v2-corpus)。原有基础版继续使用 data-v1。

<a id="target-architecture-for-the-10000-paper-comparison"></a>

## 目标架构：同一万篇论文上的三种 RAG

约 10,000 篇正文论文是这轮实验的固定语料。**Abstract 索引**只存这批论文中可用摘要的向量，一篇一条。**正文向量索引**存相同语料的正文块向量，一篇可有多条。两库共用 `paper_id`。开始评估前固定数据快照，记录有正文的论文数、摘要覆盖率和正文块数。当前 136,547 条的摘要索引仍用于下文的基础演示，正式对照时按这一万篇的论文 ID 限定范围。

**K1** 是送入论文 reranker 的唯一论文数上限，**K2** 是重排后保留的论文数上限。Adaptive RAG 中，摘要贡献数与正文补充数相加，最多为 K1。正文块候选数另计。

<a id="traditional-rag-with-full-text-retrieval"></a>

### 传统 RAG：从正文索引召回论文

```mermaid
flowchart TD
    Q["用户问题"] --> V["BGE 编码查询"]
    V --> F["在约一万篇论文的正文块索引中做 FAISS 搜索"]
    F --> G["按论文 ID 归组，以每篇最高分正文块为论文分数"]
    G --> P["取最多 K1 篇候选论文"]
    P --> R["用共享论文 reranker 重排，保留 K2 篇"]
    R --> C["在 K2 篇正文里选证据，按预算装入提示"]
    C --> A["千问生成答案，页面展示可点击原文引用"]
```

按正文块向量相似度取候选，按 `paper_id` 去重，并用每篇最高分正文块排序。如果结果集中在少数论文，就扩大段落召回范围。传统方案全程只查正文索引。

<a id="adaptive-rag-with-abstract-first-candidate-retrieval"></a>

### Adaptive RAG：摘要召回优先，用正文补足 K1

```mermaid
flowchart TD
    Q["用户问题"] --> V["BGE 编码查询"]
    V --> S["在 Abstract 索引中取最多 K1 篇"]
    S --> T["按验证集校准的相关性阈值筛选"]
    T --> D{"通过筛选的论文是否已达 K1？"}
    D -- "是" --> P["使用摘要候选"]
    D -- "否，含零篇" --> F["查正文块索引，按论文归组，排除摘要已选论文"]
    F --> M["正文候选补足缺额，合并最多 K1 篇"]
    P --> R["用共享论文 reranker 重排，保留 K2 篇"]
    M --> R
    R --> C["在 K2 篇正文里选证据，按相同预算装入提示"]
    C --> A["千问生成答案，页面展示可点击原文引用"]
```

如果摘要通过 12 篇且 K1 为 20，正文补最多 8 篇不同论文。摘要通过 0 篇时，沿用传统方案的正文召回路径。两库仍凑不满时，就重排实际找到的候选。摘要足够凑齐 K1 时，跳过**全库正文召回**，仍会读取候选论文内的相关正文块，用于统一重排和最终证据选择。

<a id="adaptive-hybrid-rag-with-keyword-and-semantic-abstract-ranking"></a>

### Adaptive Hybrid RAG：摘要关键词与语义排名融合

```mermaid
flowchart TD
    Q["用户问题"] --> D["BGE + FAISS 检索摘要"]
    Q --> B["BM25 检索同一批论文的标题和摘要"]
    D --> F["过滤低相似度结果，按 RRF 融合两份排名"]
    B --> F
    F --> P["保留最多 K1 篇唯一论文"]
    P --> A{"是否已达到 K1？"}
    A -- "否" --> C["从全文向量索引补足，按论文 ID 去重"]
    A -- "是" --> R["共享论文重排，取 K2"]
    C --> R
    R --> E["在 K2 篇正文中选证据，千问回答并显示引用"]
```

关键词分支在相同论文范围上使用标题和摘要。查询去除常用英文停用词，并保留带连字符或句点的技术术语。语义候选沿用 Adaptive 的相似度阈值，关键词候选要求 BM25 分数大于零。默认每路查最多 100 篇，K1 超过 100 时每路至少查 K1 篇。用等权 **RRF** 按排名融合，每路贡献为 `1 / (60 + rank)`，rank 从 1 开始。这样两种分数无需直接相加。单路命中也可入选，两路都命中会累加排名贡献。全文补足、重排和生成逻辑与 Adaptive 共用。页面检索记录保留融合之前的两路候选及最终入选的论文。

用 `python scripts/adaptive_hybrid_rag.py "你的问题" --k1 20 --k2 10` 运行。正式比较时，Traditional、Adaptive、Adaptive Hybrid 统一用同一组 K1/K2 与证据预算。Hybrid 和 Adaptive 的差异放在**第一轮候选召回**。除答案、引用和延迟外，逐题记录关键词是否带回语义检索遗漏的论文，以及是否因较弱的关键词匹配填满了候选池。各模式的召回精度仍须实测。

<a id="suggested-parameters"></a>

### 参数建议

| 参数 | 起步建议 | 调整依据 |
| --- | --- | --- |
| **K1，重排前论文数** | **20** | 现有 LitSearch 结果中 Recall@20 为 0.665，Recall@5 为 0.507，支持保留较宽的候选池。旧分数仅用于选起点，在固定一万篇语料上用验证集对比 K1 = 10 / 20 / 40 |
| **K2，重排后论文数** | **5** | 先给多篇来源留出空间，同时控制正文阅读量。在验证集对比 3 / 5 / 8，看论文命中、证据覆盖和延迟 |
| 全库正文召回候选 | **先取 100 个块** | 按论文去重，排除摘要已选论文。唯一论文数仍不足时，可以扩大到 200、400，先将 400 设为试跑上限。三组深度均为待测值 |
| 摘要相关性阈值 | **用验证集校准** | 记录摘要通过数、全文触发率和最后的论文召回。以有标注的候选与漏检案例选择阈值，并在正式测试前锁定 |
| 共享论文 reranker | **先试 Cross-Encoder** | 两组都给同一个模型输入「问题 + 论文标题 + 该论文的最高相似度正文块」，使用相同的段落长度上限。固定模型版本后再比较 |
| 最终正文候选与证据预算 | **K2 篇内共取 Top 24 正文块，2,048 Qwen tokens** | 按同一规则去重、装入证据，使用相同的跨论文证据优先规则和引用格式。4,096 可另开一组预算实验 |

**建议首轮配置是 K1 = 20、K2 = 5。** 20 和 5 都按论文计数。100 个召回块和 24 个待装入证据的块属于不同阶段。

<a id="controlled-comparison-and-acceptance-checks"></a>

### 公平对照与验收

1. **固定共同条件。** 两组使用同一批约 10,000 篇论文、查询、BGE 模型与索引快照。统一 reranker 及其输入、K1/K2、段落排序、证据预算、千问版本、生成配置和引用要求。唯一主要变量是 K1 候选来自哪里。对照使用未指定论文的查询；已知论文的 QASPER 题可用于单测段落检索与回答。
2. **先验证集调参，再拿独立测试集出结果。** 两组共用最终选定的 K1/K2，Adaptive 的摘要阈值也提前锁定。论文召回测试需记录相关论文在这一万篇正文语料内的覆盖率；如果使用 LitSearch，先对齐论文 ID，再明确可评估题目及其与官方全语料结果的区别。
3. **逐阶段记录结果。** 论文召回看重排前 Recall@K1、重排后 Recall@K2 与 nDCG@K2。证据与回答看证据覆盖率、可评分题的 Answer F1、引用支持率以及证据不足时的表现。把摘要贡献数、全文补足数和候选总数一起保存，方便定位具体在哪一步漏掉论文。
4. **把延迟完整计入。** 分别计摘要检索、阈值筛选、全库正文召回、候选内查正文、重排及生成，并报告端到端 p50/p95。用相同硬件、预热和缓存条件，记录 Adaptive 触发全文补查的比例，检查它是否在答案与引用质量相近时节省时间。
5. **单独检查一个边界。** 摘要凑满 K1 时，正文里才有关键术语的论文可能被漏掉。先在同一测试集标记这类失败，必要时用验证集另试「为正文召回固定预留少量名额」，将它作为扩展实验。

三条路径已接入 [ResearchPilot 页面](../implementations/rag_app.py)，共用 [论文检索与重排代码](../implementations/researchpilot/paper_retrieval.py)。通过下拉菜单选择 Traditional RAG、Adaptive RAG 或 Adaptive Hybrid RAG。重排模型为 `BAAI/bge-reranker-base`，在 CPU 上运行；首次使用时加载模型。运行结果的 **Retrieval details** 会展示两库各自的候选、重排保留的论文、全文召回是否触发及分阶段耗时。

`RAG_INDEX_ROOT` 可以指向另一个包含 `anthology_abstracts` 和 `arxiv_fulltext` 的索引目录。默认使用现有 `data/vectordb`。Adaptive 只从该正文索引包含的论文中查摘要；Traditional 只读取正文索引。因此现有缓存可用于联调，等新数据包到位再测固定约一万篇的正式语料。可用 `RAG_K1`、`RAG_K2` 和 `RAG_ABSTRACT_THRESHOLD` 调整，默认分别是 **20、5、0.55**。**0.55 是联调起点，正式实验需先校准。** 下面保留已运行的基础版架构和演示步骤。


<a id="current-baseline-architecture"></a>

## 现有基础版架构

```mermaid
flowchart TD
    U["用户输入问题，可选 ACL 论文 ID"] --> P{"指定论文 ID？"}
    P -- "是" --> I["按 ACL ID 选定论文"]
    P -- "否" --> Q["BGE 编码问题"]
    Q --> A["FAISS 标题与摘要索引：Top 20 篇"]
    I --> M{"选择检索模式"}
    A --> M
    M -- "摘要" --> S["按论文排名取摘要"]
    M -- "缓存正文" --> F["最多查 5 篇缓存论文，按相似度取 Top 24 段落"]
    F --> B["补充尚无正文命中的前 5 篇候选摘要"]
    S --> E["去重、生成证据编号，按 Qwen tokenizer 限制预算"]
    B --> E
    E --> L["本机 llama.cpp API：Qwen3-8B"]
    L --> V["检查引用编号是否来自本次证据"]
    V --> W["Streamlit 展示答案、原文片段和论文链接"]
```

BGE 负责文字向量化，FAISS 负责相似度搜索，千问负责答案生成。BGE 放在 CPU 上运行，千问推理在 3080 上运行。论文排序和段落排序都使用归一化向量的内积，等价于余弦相似度。论文得分用来筛选搜索范围，正文块在该范围内重新按各自的相似度排序。

当前应用读取 [data-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v1) 中的 `anthology_abstracts` 和 `arxiv_fulltext`。前者有 136,547 条论文向量，后者的发布说明记录了 13,232 个正文块。基础版从已缓存的正文检索。扩大覆盖率时，用相同模型与架构、匹配的 ACL ID 以及配套的索引和元数据替换数据包。

<a id="current-parameters-and-evidence"></a>

## 参数与依据

| 参数 | 当前值 | 原因 |
| --- | --- | --- |
| Embedding | `BAAI/bge-base-en-v1.5`，使用索引配置里的模型、查询前缀与长度设置 | 保持查询和预建向量使用兼容的编码方式 |
| 论文候选数 | Top 20 | LitSearch 上 Recall@20 为 0.665，Recall@5 为 0.507。20 是基于该结果选的起点 |
| 正文搜索范围 | 从候选中选择最多 5 篇有缓存的论文 | 控制正文检索范围，保留多篇论文参与比较 |
| 正文候选数 | Top 24，总计 | 给去重、正文长短差异和预算过滤留出候选。24 仍需端到端调优 |
| 正文分块 | `section-192-hdremb` | 沿用已有正文索引，同章节打包，标题与章节参与 embedding |
| 证据预算 | 2,048 tokens | 用生成器的 tokenizer 计入证据正文、标题、章节、引用标签。放不下的候选跳过 |
| 模型服务 | 千问 Qwen3-8B Q4_K_M，llama.cpp CUDA，关闭思考，单并发 | 复用 3080 已部署模型，先验收确定的本机环境 |
| 模型总窗口 | 8,192 tokens | 发送前检查完整提示 + 1,024 生成额度 + 128 安全余量 |
| 生成配置 | 最多 1,024 tokens，temperature 0.2 | 优先生成简洁的证据问答，保留足够的回答与引用空间 |

2,048-token 的依据来自既有 [QASPER 证据覆盖实验](https://github.com/linuslin0516/ResearchPilot/commit/3cb95c4)。章节分块在已知正确论文时，平均证据覆盖率从 1,024-token 条件的 65.61% 升到 80.80%。该实验的预算用 BGE tokenizer 计量，应用用 Qwen tokenizer。端到端的答案质量和引文支持率另行验证。

<a id="implementation-and-code-locations"></a>

## 实现顺序与代码位置

1. **载入数据。** [Retriever](../implementations/researchpilot/rag.py) 加载两个 FAISS 索引及 Parquet 元数据，检查索引行数与元数据行数一致。用户提供 ACL ID 时直接定位论文，其他情况执行论文级相似度检索。
2. **查找证据。** [正文搜索](../implementations/researchpilot/fulltext.py) 按已选 ACL ID 限定范围，再按正文块相似度排序。页面的多论文选项可以把每篇论文的首个命中提前，然后补其余块。找不到可用段落时，可以用已有摘要提供有限证据。
3. **装配和生成。** [Generator](../implementations/researchpilot/rag.py) 按论文 ID 和文本去重，为实际入选的片段分配 `[E1]` 等编号。调用 llama.cpp 的模板和分词接口检查长度，再调用 `/v1/chat/completions`。
4. **检查和展示引用。** [页面](../implementations/rag_app.py) 将答案中的有效编号链接到对应证据。证据区显示模型实际收到的文字、章节、ACL 论文链接以及适用的 arXiv 来源。编号校验检查引用能否定位，原文是否支持具体结论仍须人工核对。

<a id="run-and-validate-on-the-rtx-3080-host"></a>

## 在 3080 上运行与验收

1. 下载并解压预建索引。确认两个索引目录都有 `index.faiss`、`meta.parquet` 和 `config.json`。
2. 按 [本机模型服务说明](../local-llm/README.zh-CN.md) 启动千问。检查 `http://127.0.0.1:8000/health` 和 `/v1/models`。
3. 安装仓库所需的检索依赖和 Streamlit。在仓库根目录运行：

   ```powershell
   python -m streamlit run rag_app.py --server.address 127.0.0.1
   ```

4. 在 **3080 主机自己的浏览器** 打开 `http://127.0.0.1:8501/`。用摘要题、指定论文的正文题、证据不足题验证。记录实际候选、正文证据、最终回答与引用。点击引用，检查显示的原文能支持回答。
5. 本地链路验收后，再实现自动 Router 和多轮检索，并迁移到 GCP。按证据充分度自动路由、在线全文补抓、BM25 和跨论文实验属于后续阶段。
