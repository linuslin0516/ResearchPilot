[English](RAG_ACCEPTANCE_2026-12-04.md) | [简体中文](RAG_ACCEPTANCE_2026-12-04.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="local-rag-acceptance--december-4-2026"></a>

# 本地RAG验收 —— 2026年12月4日

**结果：在RTX 3080主机上基本实时集成测试通过。** 实现了真实的BGE检索，使用了已发布的FAISS索引，本地Qwen生成，以及可点击的证据。这是功能验收记录，不是正式的答案质量基准。

<a id="code-and-data-provenance"></a>

## 代码和数据溯源

- 测试的运行时代码：`685ae809ee0eb8a9f23f82705a081058916190ed` 在 `Michael` 上，包括 `rag_app.py`、`researchpilot/rag.py`，以及在 `fulltext.py` 中共享的CPU嵌入路径。
- 工作在独立的 `ResearchPilot-rag-check` 工作树上进行，位于 `codex/rag-acceptance`。原始的 `ResearchPilot` 检出及其未提交的实验文件被保留。团队成员的文档提交 `6bb12af` 在添加此报告前进行了快进合并；它没有改变运行时代码。
- 私有仓库发布：[data-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v1)，资产 `vectordb.tar.gz`，625,730,953 字节，SHA256 `0989fc59631f6a26ddae68681c9916b5397f82513fc90937a8d13ed17e757d68`。
- 仅提取了 `anthology_abstracts` 和 `arxiv_fulltext`。实际索引/元数据数量：**136,547 个摘要向量** 和 **13,232 个全文块**，均为 768 维度。没有新的索引构建，没有在线论文获取，没有使用QASPER/LitSearch提取，也没有使用GCP资源。
- 嵌入：缓存的 `BAAI/bge-base-en-v1.5`，修订版 `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`，CPU，归一化向量，发布时的查询前缀和 512-token 编码器限制。全文搜索使用发布时FAISS存储中的限定向量。
- 生成：`researchpilot-qwen3-8b`，Qwen3-8B Q4_K_M，llama.cpp b12977, CUDA。RTX 3080 10,240 MiB，NVIDIA驱动 610.47. 服务器日志确认 **37/37 层已加载到 GPU**，CUDA模型缓冲区 4,455.34 MiB，上下文 8,192 和一个槽位。最终空闲检查时整卡内存为 7,744 MiB；这包括其他GPU用户，不是仅模型内存。
- 生成限制：证据 2,048 Qwen tokens 包括标签/标题/章节；答案最大值 1,024；温度 0.2；服务器配置禁用思考；在检查渲染提示时使用 128-token 安全余量。

<a id="reproduce-on-the-current-windows-host"></a>

## 在当前Windows主机上复现

应用程序使用相邻原始检出中的现有Python 3.12 环境。从 `ResearchPilot-rag-check` 在PowerShell中：

```powershell
$python = (Resolve-Path ../ResearchPilot/.venv312/Scripts/python.exe).Path
$env:HF_HUB_CACHE = (Resolve-Path ../ResearchPilot/data/raw/hf_cache/hub).Path
$env:HF_HUB_OFFLINE = '1'
$env:LLM_BASE_URL = 'http://127.0.0.1:8000/v1'
$env:LLM_MODEL = 'researchpilot-qwen3-8b'
$env:PYTHONIOENCODING = 'utf-8'

# If the model is stopped, start the existing deployment first.
& ../llm-runtime/start-server.ps1 -ModelName qwen
Invoke-RestMethod http://127.0.0.1:8000/health

# Run in its own terminal; Ctrl+C stops the app.
& $python -m streamlit run rag_app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

如果端口 8501 已经服务于当前应用，请使用该端口而不是启动另一个进程。机器重启后，应用和模型不会自动启动。在全新克隆的环境中，请遵循 [模型安装指南](../local-llm/README.zh-CN.md)，在 `data/vectordb` 下恢复两个索引，并安装仓库依赖项以及 Streamlit。离线模式要求 BGE 缓存已经存在；否则请先获取该模型。不要将主机特定的缓存路径复制到另一台机器上。

对于此次验收，缺失的包被安装到了现有的环境中：`faiss-cpu==1.16.0`、`pandas==3.0.6`、`pyarrow==26.0.1`、`pylatexenc==2.11`、`requests==2.31.0` 和 `streamlit==1.68.0`。现有的包包括 `sentence-transformers==6.3.0`、`transformers==5.26.0`、`torch==2.11.0+cu128`、`numpy==2.5.3` 和 `rank-bm25==0.2.2`。这记录的是观察到的版本，而不是跨平台的依赖锁定。

打开 **http://127.0.0.1:8501/** 在 3080 主机的浏览器中。模型 API 是 **http://127.0.0.1:8000/v1**。两个监听器都被检查为 `127.0.0.1`，因此这些地址无法从 Mac 或局域网访问。未更改防火墙/公共访问设置。

<a id="four-real-questions"></a>

## 四个真实问题

首次运行 API 产生了以下结果。时间包括检索、分词/模板调用、生成以及加载检索器后的证据验证；不包括初始的 BGE/index 加载时间。单次运行时间不是吞吐量基准。

| 案例和UI设置 | 问题 | 观察结果 | 候选块/正文块 | 证据 token | 总时间 |
| --- | --- | --- | --- | --- | --- |
| 仅摘要；ID为空 | 用于评估摘要生成中的事实一致性有哪些方法？ | 引用了真实的摘要，包括FactCC（`2020.emnlp-main.750`）。广泛回答还混合了评估方法与事实性改进方法；相关性需要进一步优化。 | 20 / 0 | 2,012 | 5.657 秒 |
| 缓存全文；ID `L16-1130` | 为什么在评估科学文章的摘要时，ROUGE可能会产生误导，本文讨论了哪些替代方法？ | 解释了词汇重叠/同义转换的限制和SERA；引用了所请求论文的“结果与讨论”、“引言”和“结论”部分。 | 24 / 24 | 2,007 | 2.682 秒 |
| 缓存全文；ID `L16-1130` | 实验中报告的RTX 5090 GPU内存消耗和以美元计算的电费是多少？ | 精确值：`The available evidence is insufficient to answer this question.` 无引用。此回答来自实时模型，尽管检索到了证据。 | 24 / 24 | 1,981 | 1.266 秒 |
| 缓存全文；ID为空 | 在《重新审视科学文章的摘要评估》中讨论了ROUGE的哪些局限性？ | 自动论文检索后进行范围正文检索，找到`L16-1130`；使用其全文片段进行回答。 | 27 / 24 | 2,036 | 3.780 秒 |

<a id="evidence-and-browser-checks"></a>

## 证据和浏览器检查

真实API框架记录了实际的请求消息和响应，检索了候选内容、时间以及引用文本的SHA256值。每个显示的来源的论文ID和确切文本均与相应的索引元数据匹配；每个引用的来源均存在于实时生成输入中。未使用手工制作的证据或模拟API。

所有四个问题也通过Streamlit表单提交。实际浏览器点击确认：

- 摘要答案 `[E3]` 跳转至 `#source-E3`，标题 `[E3] Evaluating the Factual Consistency of Abstractive Text Summarization`，匹配 FactCC 摘要。标题距离视口顶部大约 60 CSS 像素。
- 明确论文答案 `[E5]` 跳转至 `#source-E5`，结论证据为 *Revisiting Summarization Evaluation for Scientific Articles*。匹配的证据可见；其论文链接为 ACL `L16-1130` 和 arXiv `1604.00400`。
- 不足证据的提交将之前的答案替换为拒绝，并移除了所有之前的来源块。
- 自动两阶段答案 `[E11]` 跳转至 `#source-E11`，同一论文的 **Results and Discussion ::: Rouge** 证据，距离视口顶部大约 60 CSS 像素。显示的段落解释了科学同义改写和术语变化，以及为何术语匹配可能不准确。

内部引用跳转到应用中提取的精确证据。外部 ACL/arXiv 按钮链接到论文，而不是具体的 PDF 页面或字符范围。索引文本转换为 LaTeX/纯文本，可能包含转换后的痕迹。模型采样可能改变措辞和引用 ID 的子集，每个答案的 ID 映射仅对该答案有效。

要重新运行自动的实时断言，当 Qwen 正在运行且环境如上设置时：

```powershell
& $python scripts/check_live_rag.py
```

它进行真实的生成调用，需要可回答情况下的引用，将 ID/标题/章节/文本块与实际提示进行比对，将源文本与索引元数据匹配，检查证据预算，需要真实正文证据的完整文本情况，并对不足证据的情况断言精确的拒绝。任何失败的要求都会导致错误退出。浏览器导航仍需单独手动检查。每次完成的案例后都会记录跟踪信息；在处理运行前需要最后的 `PASS all four live cases` 行。

提交的脚本本身已成功运行于实时系统：

```text
PASS abstract: 20 candidates, 2012 evidence tokens, 4.993s
PASS paper_fulltext: 24 candidates, 2007 evidence tokens, 2.401s
PASS insufficient: 24 candidates, 1981 evidence tokens, 0.774s
PASS two_stage: 27 candidates, 2036 evidence tokens, 3.465s
PASS all four live cases
```

<a id="local-logs-and-terminal-inspection"></a>

## 本地日志和终端检查

原始跟踪和日志保存在忽略路径下，不会上传：

- `data/raw/acceptance/live-rag.json`：初始运行，实际模型输入/输出和源哈希。
- `data/raw/acceptance/recheck-live-rag.json`：可重用脚本的最近一次运行。
- `data/raw/acceptance/app.stdout.log` 和 `app.stderr.log`：运行页面日志。
- 相邻的 `llm-runtime/logs/server-qwen-20261204-012521.stderr.log`：活动模型的原始日志；在切换/重启后再次检查 `server-process.json`。

```powershell
Get-Content data/raw/acceptance/app.stderr.log -Tail 30 -Wait
# In another terminal:
$modelInfo = Get-Content ../llm-runtime/server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $modelInfo.stderr -Tail 30 -Wait
```

Ctrl+C 仅结束日志查看。健康检查返回了 `{"status":"ok"}` 用于模型，以及 `ok` 用于 `http://127.0.0.1:8501/_stcore/health`。由于使用了缓存的 BGE 模型并成功运行，因此预期会出现一个离线 Hugging Face 警告。

<a id="remaining-limitations"></a>

## 剩余限制

- 基础集成已通过；答案 F1、证据 F1、引用精确度和鲁棒性不可回答性评估仍待完成。正确的引用身份并不能证明每个主张都有支持。
- 运行时拒绝未知的引用 ID，但尚未拒绝所有没有引用的实质性答案，也未自动验证主张蕴含。实时验收脚本仅在其三个可回答情况中捕获缺失的引用。
- 仅摘要检索可能会产生过于宽泛的答案。第一个问题暴露了这一点：相关事实性文献包括评估和改进方法。
- 正文覆盖范围仅限于现有的 13,232 片段。未添加路由器、多跳循环、重排序器、新的在线全文摄入或云部署。多篇论文选项和其他模型在此 RAG 验收中未被评估。
- 每个答案的证据 ID 不是稳定的片段标识符。外部论文深度链接和持久的片段溯源仍为未来工作。
- 生成器目前依赖于 llama.cpp 的 `/tokenize` 和 `/apply-template`，以及聊天 API；还需要另一个 OpenAI 兼容主机进行适配器验证。

在这些情况下未观察到任何阻塞运行时缺陷，因此生产 RAG 代码保持不变。此次跟进增加了可重复的实时检查、验收记录和当前状态文档。
