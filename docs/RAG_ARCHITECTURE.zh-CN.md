# ResearchPilot 基础 RAG 架构与实现

第一版在 RTX 3080 主机上使用两级向量检索。先从 ACL Anthology 找论文，再到已有正文索引找段落。自托管的千问依据选中的证据生成回答，用户可以点击引用看模型实际收到的原文。

## 系统架构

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

## 实现顺序与代码位置

1. **载入数据。** [Retriever](../researchpilot/rag.py) 加载两个 FAISS 索引及 Parquet 元数据，检查索引行数与元数据行数一致。用户提供 ACL ID 时直接定位论文，其他情况执行论文级相似度检索。
2. **查找证据。** [正文搜索](../researchpilot/fulltext.py) 按已选 ACL ID 限定范围，再按正文块相似度排序。页面的多论文选项可以把每篇论文的首个命中提前，然后补其余块。找不到可用段落时，可以用已有摘要提供有限证据。
3. **装配和生成。** [Generator](../researchpilot/rag.py) 按论文 ID 和文本去重，为实际入选的片段分配 `[E1]` 等编号。调用 llama.cpp 的模板和分词接口检查长度，再调用 `/v1/chat/completions`。
4. **检查和展示引用。** [页面](../rag_app.py) 将答案中的有效编号链接到对应证据。证据区显示模型实际收到的文字、章节、ACL 论文链接以及适用的 arXiv 来源。编号校验检查引用能否定位，原文是否支持具体结论仍须人工核对。

## 在 3080 上运行与验收

1. 下载并解压预建索引。确认两个索引目录都有 `index.faiss`、`meta.parquet` 和 `config.json`。
2. 按 [本机模型服务说明](../deployment/local-llm/README.md) 启动千问。检查 `http://127.0.0.1:8000/health` 和 `/v1/models`。
3. 安装仓库所需的检索依赖和 Streamlit。在仓库根目录运行：

   ```powershell
   python -m streamlit run rag_app.py --server.address 127.0.0.1
   ```

4. 在 **3080 主机自己的浏览器** 打开 `http://127.0.0.1:8501/`。用摘要题、指定论文的正文题、证据不足题验证。记录实际候选、正文证据、最终回答与引用。点击引用，检查显示的原文能支持回答。
5. 本地链路验收后，再实现自动 Router 和多轮检索，并迁移到 GCP。Router、在线全文补抓、BM25、reranker 和跨论文实验属于后续阶段。
