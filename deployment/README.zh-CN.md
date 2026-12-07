[English](README.md) | [简体中文](README.zh-CN.md)

<a id="final-deployment-group-a"></a>

# 最终部署：Group A

此目录可以复制出仓库并独立运行。它不导入 `exploration/`，也不需要数据构建脚本。`backend/researchpilot/` 包含所选的 RAG；`frontend/app.py` 是现有 Streamlit UI 适配到此单一管道的版本。此次重构中没有新增 REST API。

<a id="fixed-behavior"></a>

## RAG 过程展示与流式输出

英文前端实时显示召回、重排和证据装配阶段，再逐段显示千问的真实输出。回答完成后展开 **Explore the RAG process**，可查看候选块原文、召回来源、重排分数、分数排名、考虑问题覆盖后的选择顺序、预算筛除原因、实际发送证据和最终引用，并可导出 JSON。

Group A 的选择顺序不一定等于分数排名；相关性分数也不代表事实正确率。24 块中只有符合 4,096-token 预算的部分进入提示。检索和生成提示不变，前端改为 SSE 流式，CLI 保持原来的同步输出。断流、截断或无效引用会使本次答案失败，临时文本不会保留为正式答案。

详见 [12 月 7 日验收记录](docs/STREAMING_VALIDATION_2026-12-07.md)。检索必须完成后才开始生成；流式输出不意味着整个 RAG 能在数秒内完成。

## 固定行为

- data-v2, `section-384-hdremb`, `BAAI/bge-base-en-v1.5`。
- 聚焦混合召回、去重，最多 48 个 CrossEncoder 候选项 → 最多 24 个片段。
- 使用原始Group A生成提示；没有条目式答案检查清单、规划LLM或LLM审计。
- 证据预算 4096 包括标题；输出上限 1024；温度 0.2；上下文计算 8192 包含 128-token 的预留。
- 摘要稠密是可选的，默认关闭。标题/摘要词汇召回保持启用。
- 嵌入和 `BAAI/bge-reranker-base` 默认在 CPU 上使用四个线程执行，与实验一致。Qwen3-8B Q4_K_M 在 GPU 上单独提供。

<a id="native-startup"></a>

## 原生启动

使用 Python 3.12, 安装合适的 PyTorch wheel 安装包，然后：

```bash
cd deployment
python -m pip install -r requirements.txt
export RAG_INDEX_ROOT=/absolute/path/to/data/vectordb
export RAG_FULLTEXT_DIRECTORY=/absolute/path/to/data/vectordb/papers_fulltext_384
export LLM_BASE_URL=http://127.0.0.1:8000/v1
export LLM_MODEL=researchpilot-qwen3-8b
python scripts/check_assets.py
python scripts/check_service.py
python scripts/run_rag.py "Your research question"
# Optional per invocation:
python scripts/run_rag.py "Your research question" --abstract-dense
python -m streamlit run frontend/app.py
```

PowerShell 环境语法是 `$env:RAG_INDEX_ROOT='C:\absolute\path\data\vectordb'`；其他路径使用相同的变量名。CLI 和前端设置自己的导入路径，可以从另一个工作目录启动。前端暴露了一个未勾选的摘要语义搜索复选框。

LLM 服务器必须提供 `/tokenize`、`/apply-template` 和 `/v1/chat/completions`，如同 llama.cpp 一样。仅有一个通用的 OpenAI 兼容聊天端点是不够的。配置 Qwen 推理关闭，上下文 8192 和上述模型别名。`check_service.py` 在不生成答案的情况下执行健康/分词/模板检查。现有的 Windows 多模型服务工具保留在 [exploration/local-llm](../exploration/local-llm/README.zh-CN.md)；部署运行时不导入它们。

<a id="container-configuration"></a>

## 容器配置

```bash
cd deployment
cp configs/env.example .env
# Set the absolute RAG_DATA_HOST_PATH and your LLM endpoint in .env.
docker compose config --quiet
docker compose up --build -d
```

仅此目录是构建上下文。索引和元数据以只读方式挂载在 `/data`；模型下载使用持久化的 `/cache` 卷。应用程序绑定到主机的 loopback 端口 8501。在发布时将其置于云入口/认证层后面。Qwen 服务器是外部的，不是由 Compose 启动的。在 Linux 云部署中，一个仅绑定到 `127.0.0.1` 的主机 llama.cpp 服务器无法通过容器主机网关访问：使用适当可达的私有端点或相同的私有容器网络。不要公开暴露未认证的推理端口。

容器健康检查仅检查网络进程，而不是语料库或模型就绪状态。在提供查询之前，在运行时环境中运行两个预检脚本。由于本地 Docker 守护进程未运行，此次重组期间未执行容器构建；请参见 [验证](docs/VALIDATION.zh-CN.md)。

<a id="checks"></a>

## 检查

```bash
# From deployment:
PYTHONPATH=backend python -m unittest discover -s tests -v
```

在 PowerShell 中使用 `$env:PYTHONPATH=(Resolve-Path backend).Path` 在 unittest 命令之前。测试使用测试夹具，不生成基准。请参见 [架构](docs/ARCHITECTURE.zh-CN.md)、[资产](docs/ASSETS.zh-CN.md) 和 [验证](docs/VALIDATION.zh-CN.md)。

<a id="manual-fallback-traditional-4824"></a>

## 手动回退：传统 48→24

[传统 48→24 CLI](fallbacks/traditional_48_rag.py) 使用混合检索最多 48 个片段，交叉编码器重排序最多 24 个片段，并使用一个 Qwen 生成，带有 4,096 个标记的证据预算。从仓库根目录使用探索环境、匹配的索引和配置的 Qwen 端点手动运行它。

```bash
python deployment/fallbacks/traditional_48_rag.py "QUESTION" --dataset data-v2 --index-root PATH
```
