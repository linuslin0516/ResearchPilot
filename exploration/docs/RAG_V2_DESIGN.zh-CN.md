[English](RAG_V2_DESIGN.en.md) | [简体中文](RAG_V2_DESIGN.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

# Traditional Hybrid 与 Adaptive V2：架构及实现

[English overview](RAG_V2_DESIGN.en.md) · [V1 历史架构](RAG_ARCHITECTURE.zh-CN.md)

2026-12-05：用户已授权实现并合并到 Michael。本文替代 12 月 4 日的待确认提案，描述当前代码。**摘要 dense 可选且默认关闭；正文 dense 和 BM25 必选。** 代码合并不代表生产部署或质量提升已经验收。



## Focused 48→24：方法定位、子问召回、单次逐项回答

入口：`python scripts/traditional_48_focused_rag.py "QUESTION" --dataset data-v2 --index-root PATH`。模式`traditional-48-focused`，原`traditional-48`保留对照。

```mermaid
flowchart TD
    Q[用户问题] --> M[语料标题/摘要/项目链接识别方法]
    Q --> S[规则拆分最多6个显式子问]
    M --> R[原混合召回＋子问dense＋限定论文正文BM25]
    S --> R
    R --> D[同标题同文本跨ID去重]
    D --> F[兼顾子问与匹配方法，最多48块]
    F --> X[CrossEncoder，最多48对]
    X --> T[相关性门槛下优先子问/对象覆盖，最多24块]
    T --> P[4096 tokens装填]
    P --> G[单次逐项回答，无LLM规划或审核]
```

方法别名只从语料提取：标题前缀/首字母、摘要自我介绍、GitHub项目名及重复首字母缩写。只绑定唯一规范化标题组；不同标题之间歧义则不强绑。最多4个方法。重复标题ID合并，只有同标题且空白归一后完全相同的正文去重，保留全部来源；不合并否定或数字不同的段落。

子问以问题中的逗号、问号、分号、and/versus拆分，保留方法名，最多6条；是启发式，不保证完整理解复杂句。没有读取gold答案、题号、评分点或硬编码测试论文ID。原混合召回保留全文dense、标题/摘要BM25和可选摘要dense。补召回在已解析方法论文（含重复ID）及原候选前12篇内，每子问取12个dense和12个正BM25分数正文块；同时每子问全库dense取12块。显式paper_id禁止全库补召回。

等权RRF融合后，Top48先给每子问最多2个候选、每个已解析方法最多3个有问题词匹配候选，其余按融合分数补足。重排每块只调用一次CrossEncoder，以最强召回子问加原问题作为query；仍CPU、每批32、512-token输入上限。重排后在分数>=0.5的候选中优先覆盖子问和匹配方法，再按分数补足24，优先顺序延续到预算装填。相关性或标题匹配不是语义支持证明；证据标签标明matched method paper或attribution unverified，不宣称段落全部是原始设置。

A/B测试：A使用优化召回＋原单次回答提示；B使用完全相同证据＋逐项回答提示。B强调精确数字/日期、原方法与后续变体的区分、逐项引用及局部证据不足；不新增LLM审核。两组4096证据tokens、输出1024、temperature=0.2。逐题只计算一次共享检索，轮换AB顺序；验证实际证据文本哈希相同。报告每组时间为共享检索实测时间＋该组回答/装填时间，非两次独立检索计时，并披露缓存影响。原14题为开发诊断子集，不用于泛化结论。


## 新增独立入口：Traditional 48→24

`python deployment/fallbacks/traditional_48_rag.py "问题" --dataset data-v2 --index-root PATH`

```mermaid
flowchart LR
    Q[问题] --> H[混合召回融合 Top48 chunks]
    H --> R[仅对这48块 CrossEncoder 重排]
    R --> T[Top24 chunks]
    T --> P[4096-token 证据装填]
    P --> G[Qwen 单次回答]
```

模式名为`traditional-48`，与`traditional`的Top20种子论文全段落重排入口分开。正文dense和标题/摘要BM25必选，摘要dense可选默认关。BM25命中论文映射为该论文最相关正文chunk，保持BM25论文排名；与dense chunk排名等权RRF融合（k=60）取最多48个唯一chunk。仅对这48个候选打分，不枚举对应论文全部段落，也没有K2筛论文。数据不足48时按实际数量处理。

重排器沿用`BAAI/bge-reranker-base`，CPU、每批32、每对输入最多512 tokens；按分数取最多24块。同分按paper_id/chunk_id排序。显式paper_id只在指定论文dense取48块再重排。`--k1`固定48，`--k2`不参与此模式；`--compare`不改变重排顺序。Qwen、提示词、温度0.2、输出上限1024、引用校验均不变。4096预算含证据标题/编号，因此可能只装入24块的一部分，不会强行超预算。运行时不做补检索、子问规划或答案审核。


## 1. 两部分的职责

| 模式 | 必选召回 | 可选召回 | 后续处理 |
|---|---|---|---|
| `traditional` | 全库正文 BGE dense + 标题/摘要 BM25 | 摘要 BGE dense，默认关 | Top20 chunk定位论文、全部段落重排Top24、预算装填、一次生成 |
| `adaptive-v2` | 同上，不允许关闭任一必选分支 | 同上 | 子问规划、论文与最终段落重排、去重、证据缺口补查、答案审核与修订 |
| `traditional-v1` | 旧正文 dense | 无 | 保留原检索逻辑，便于对照 |
| `adaptive` / `adaptive-hybrid` | 旧摘要优先及候选数门控 | 沿用旧语义 | 旧实验兼容入口，不是 V2 |

这里 Hybrid 指 **dense + BM25 的检索组合**，不是删除 BGE 编码。BGE 仍负责正文语义分支，BM25 同时提供关键词分支。目前 BM25 索引标题/摘要文本，**不是全文 BM25**。关闭摘要 dense 不等于不使用摘要文本；关闭时不会加载或查询摘要向量索引。

## 2. Traditional：Top20 chunks 定位论文，再重排全部段落

2026-12-05 更新：K1现在计chunk，默认20；取消Traditional的K2筛论文。Adaptive V2及旧模式不变。此前36题报告属于修改前的检索实现，不能代表本次修改效果。

```mermaid
flowchart TD
    Q[问题] --> D[全库正文 dense chunks]
    Q --> B[标题与摘要 BM25 论文]
    Q -. 可选默认关 .-> A[摘要 dense 论文]
    B --> M[每篇映射到最相关正文 chunk]
    A --> M
    D --> F[chunk 级 RRF 融合取 Top20]
    M --> F
    F --> P[按 paper_id 去重：最多20篇]
    P --> R[枚举这些论文全部正文 chunks]
    R --> C[CrossEncoder 分批评分并排序]
    C --> T[取 Top24 chunks]
    T --> E[4096 Qwen tokens 整块装填]
    E --> G[一次生成与引用编号校验]
```

正文dense分支取最多max(40,K1)个chunk；BM25及可选摘要dense各取最多max(40,K1)篇论文，并按其原论文排名映射到每篇dense最相关chunk。三个chunk排名按等权RRF（k=60）融合后取K1。BM25仍索引标题/摘要，不是全文BM25。

同一论文可占多个种子chunk；不为了凑20篇而继续扩展。确定paper_id集合后直接枚举其全部非空正文chunk，逐个CrossEncoder评分，每批32个，没有代表段落筛论文，也没有64块或其他重排前截断。按评分降序取最多24块，同分按paper_id/chunk_id排序。当前重排器每对输入最长512 tokens，超长输入沿用模型截断行为；枚举全部chunk不意味着每块全文都能在512内被评分。

最终仍按Qwen tokenizer计入编号、标题和章节，4096预算内整块装填，装不下就跳过。因此Top24不保证全部送入LLM。`--compare`不再覆盖Traditional的最终重排顺序；`--k2`保留为共享接口兼容参数，但Traditional不使用其值筛论文。显式paper_id只对该论文全部chunks重排，不执行全库召回。

trace新增k1_unit、seed_chunk_ids、reranked_chunk_count、final_chunk_ids、final_reranker_scores；k2记录null，candidates与retained_papers均为种子对应论文。全部段落重排可能增加CPU延迟，尚未重新跑答案质量或真实耗时测试。

## 3. 新 Adaptive V2 的流程

```mermaid
flowchart TD
    Q["问题"] --> S["规划最多 8 个子问：一次 Qwen"]
    S --> N["从语料标题保守识别明确方法缩写"]
    N --> R["必选正文 dense 与 BM25；可选摘要 dense"]
    R --> K["融合 K1；论文重排到 K2"]
    K --> P["原问题与子问检索段落，兼顾明确命名论文"]
    P --> W["可追溯原文窗口、最终 CrossEncoder 重排、去重"]
    W --> C["按子问装填：最多 24 块、4096 evidence tokens"]
    C --> E["检查候选支持与预算缺口：不是事实证明"]
    E --> T{"存在缺口且尚未补查？"}
    T -->|"是：最多 2 条子问查询"| R
    T -->|"否"| G["按子问生成；缺失只标记对应部分"]
    G --> A["一次语义审核；校验引句与原文、引用 ID"]
    A --> V{"需要修订且尚有额度？"}
    V -->|"是"| X["一次受限修订，不再检索"]
    V -->|"否"| O["输出答案、来源、未核验或未完成状态"]
    X --> O
```

补查计数在整个请求内共享，重新进入召回节点不会重置。补查后无论是否充分都进入回答阶段；修订不会触发新的补查。总计最多 4 次模型调用：规划 1 次、初稿 1 次、审核 1 次、修订 1 次。每次失败的已发送调用也计数。

### 3.1 召回、实体与段落

- 规划只读取用户问题，不读取测试集答案、gold 论文或评分要点。输出无效时退回未拆分原问题，并记录规划失败。
- 方法解析只依据用户实际写出的全大写缩写和语料标题的完整前缀或首字母前缀。最多保护 4 篇明确匹配论文，进入 K1/K2；不使用人工写死的 DPR 等论文 ID。标题匹配有歧义时不解析。此规则不能识别所有别名，也不是完整实体链接系统。
- 在 K2 内同时检索原问题及最多 8 个子问；明确命名论文额外提供少量定向段落，避免后续论文占满候选。各查询轮流贡献候选，正常轮最多 120 个原文窗口。
- 最终段落按原问题重排，子问各对最多 10 个相关候选评分。优先为每个有候选支持的子问提供证据，再补充其它段落。每篇默认软上限 4 块；其它论文都获得机会后才放宽，所以这不是绝对上限。
- 单对 CrossEncoder 输入不超过 512 tokens：查询截到 96、标题/章节截到 48、正文窗口最多 360；正文窗口步长 320。保留原文字符偏移，而不是解码生成伪引句。
- 正常轮最多 40 次论文窗口评分、120 次段落评分、80 次子问评分；补查轮最多 20+40+20 次。请求内最多 **320 对**，超限拒绝继续评分。
- 去重采取保守策略：同论文文本仅空白差异，或同 chunk 内已被保留窗口完全包含的片段。不会用词集合相似就删除否定词、数字或实验限定条件。跨论文不合并；尚未实现一般语义近重复检测。

### 3.2 系统如何知道遗漏

系统不知道标准答案。它检查的是“问题拆出的要求 → 当前证据 → 回答”之间是否对应，不能保证识别所有隐含要求。

**生成前**：对每个子问用 CrossEncoder 相关性分数作启发式候选检查，Sigmoid 后阈值为 0.5。状态只有 `candidate_support`、`missing`、`budget_limited`；`semantic_support_verified` 始终为 false。不能把这个分数视为事实概率，也不能靠它确定源冲突。问原始方法且解析到原论文时，其他论文不会单独使该项通过候选检查；这是保守策略，可能漏计有效二手证据。

**生成后**：一次 Qwen 审核逐项返回已回应、遗漏、错误或不确定，以及精确证据引句和答案片段。程序要求引句确实存在于实际输入的来源中，答案片段也确实存在。原始方法问题如果审核只引用其他论文，程序强制降为归属未核验，并请求一次修订。审核只是建议，不是正式评分标准。

出现遗漏/错误、归属未核验、非法引用、无引用或输出截断时，可统一使用一次修订额度。修订后只再做确定性检查，不再调用模型自评；结果保持未核验。审核 JSON 无效或引句捏造不会被当成通过。两次都截断时返回 `incomplete`，不伪装成功。

自检仍可能误判：本机功能验收首版曾把后续论文参数归到原始 DPR，审核也同意了错误说法。因此增加了上述语料标题解析和归属防护，但**不能据此宣称语义正确性得到保证**。开放问题、未识别别名、同论文内多个实验、源文本冲突仍需独立复核。

## 4. 预算、数据与输出

| 项目 | 当前实现 |
|---|---|
| 证据 | 默认最大 4,096 Qwen tokens，包含标题、章节、编号；最多 24 块 |
| 补查 | 最多一轮、最多 2 条针对性查询；旧/新候选重新融合，旧/新证据重新装填整个预算，不追加第二份预算 |
| LLM 输出 | 规划 512、初稿 1,024、审核 768、修订 1,024 tokens；temperature=0 |
| 上下文 | 每次用 `/apply-template` 和 `/tokenize` 检查 8,192 上限及 128 余量；不静默删证据。审核或修订超限会保留明确失败状态 |
| 旧/传统生成 | 保留既有 temperature=0.2；因此当前两个入口不是已控制全部变量的质量实验 |
| 来源 | paper_id、chunk_id、章节、原始 chunk hash、chunk 内字符窗口、索引源 spans（存在时）、窗口 hash、重复来源 |
| 数据 | 使用显式索引路径；支持现有 192 或 384，不重建、不覆盖；384 用 `--fulltext-directory` 指定 |
| 资源 | 当前 BGE 和 CrossEncoder 使用 CPU；本机 Qwen 服务可运行于 RTX 3080。此次未改 embeddings 设备策略 |

V2 返回实际 `packed_sources`、各轮召回路径、子问状态、审核结果、调用数/时延、输入 hash、重排对数和失败信息。`reviewed_provisional` 仅表示审核结构通过，绝非“正确答案”。`unverified`、`partial_or_insufficient`、`incomplete` 必须保留给调用者。

## 5. 使用方式与前端开关

```bash
# 混合检索的传统 RAG；摘要 dense 默认关闭
python scripts/traditional_rag.py "Your question" --dataset data-v2 --index-root /path/to/vectordb --k1 20 --k2 10

# 新流程；正文 dense 和 BM25 始终执行
python scripts/adaptive_v2_rag.py "Your question" --dataset data-v2 --index-root /path/to/vectordb --k1 20 --k2 10

# 用户自选加入摘要 dense
python scripts/adaptive_v2_rag.py "Your question" --dataset data-v2 --index-root /path/to/vectordb --abstract-dense

# 显式选择独立 384 索引，不覆盖默认 papers_fulltext
python scripts/adaptive_v2_rag.py "Your question" --dataset data-v2 --index-root /path/to/vectordb --fulltext-directory /path/to/papers_fulltext_384

# 原 Traditional 检索复现入口；旧 2048 预算须显式传入
python scripts/traditional_v1_rag.py "Your question" --dataset data-v2 --evidence-budget 2048
```

Python 接口：`PaperRetriever(..., abstract_dense=False)`；新流程使用 `AdaptivePipeline(retriever, Generator()).run(question)`，不要直接调用 `retrieve(..., "adaptive-v2")` 绕过检查流程。

现有 Streamlit 已接入默认不勾选的 **Include abstract semantic search** 开关，作用于 Traditional 和 Adaptive V2。后续前端可复用同一布尔参数；本次未部署前端服务。`RAG_FULLTEXT_DIRECTORY` 可在部署环境选择 384，`RAG_K1` / `RAG_K2` 控制论文数量。旧模式仍保持旧摘要语义，界面明确标为 Legacy。

## 6. 验证与后续评测

运行 `python -m unittest discover -s tests -v` 验证默认不查摘要向量、可选分支不关闭必选分支、原文/预算、去重不丢数字和否定、一次补查、四次调用上限、假审核引句、非法引用、重复截断及原论文归属防护。

`scripts/check_rag_v2.py --index-root ... --output ...` 是少量真实索引/Qwen 功能验收，验证 384 来源窗口、计数和开关；**不是正式准确率对照实验**。完整原始输出保存在指定隔离目录，不自动上传语料或答案。当前验收结果见 [验收记录](RAG_V2_ACCEPTANCE_2026-12-05.md)。

原 50 题已经用于诊断，只作开发/回归集。正式比较需独立测试集，固定数据版本、采样参数、共同预算并配对轮换；消融区分混合召回、段落重排、子问检查的贡献。包括答案正确性、完整性、全对比例、证据 recall/precision、额外错误、时延和调用成本。指定 gold 来源缺席不自动等于没有有效证据。不能使用运行中的 Qwen 自检作为正式评分金标准。

子问保留单个实质词的要求（例如which GPUs、target）。生成清单使用原始问题片段；方法名只补到检索查询中，避免重复标题。已增加短子问回归测试。
