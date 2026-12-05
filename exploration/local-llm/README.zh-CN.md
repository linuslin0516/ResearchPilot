[English](README.md) | [简体中文](README.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="local-llm-deployment"></a>

# 本地LLM部署

在Windows x64上可复现Qwen3-8B、Llama-3.1-8B-Instruct以及DeepSeek-R1-Distill-Llama-8B的部署，使用RTX 3080 10 GB显卡。每次仅运行一个模型，使用llama.cpp b12977配合CUDA 12.4运行时DLL。测试的上下文为8192个token，单个生成槽。

本目录包含部署脚本、模型清单、英文API客户端以及完整的部署历史。仓库级别的[RAG适配器](../implementations/researchpilot/rag.py)和[Streamlit UI](../implementations/rag_app.py)现在使用此服务。查看[live RAG验收报告](../docs/RAG_ACCEPTANCE_2026-12-04.zh-CN.md)了解结果、启动命令和限制。以下部署日志是历史记录；其早期待办事项不是当前的RAG状态。

<a id="prerequisites"></a>

## 前提条件

- Windows x64, PowerShell、curl.exe以及兼容驱动的NVIDIA GPU。
- Python 3.10+用于标准库API客户端；此客户端无需pip包。
- 约20 GB的空闲磁盘空间，用于三个模型、运行时存档和提取的二进制文件，加上预留空间。
- 查看[MODELS.md](MODELS.zh-CN.md)中链接的上游许可证。Llama和DeepSeek GGUF文件是社区量化版本；只有Qwen GGUF由原始模型供应商发布。

此部署路径无需CUDA Toolkit、WSL、Docker、系统级Python更改或云资源。

<a id="install"></a>

## 安装

在仓库根目录使用PowerShell：

```powershell
Set-Location deployment/local-llm

# Inspect exact pinned download URLs and hashes without making changes.
.\install.ps1 -Models qwen,llama,deepseek -Plan

# Downloads and verifies the runtime and selected model weights; does not start a service.
.\install.ps1 -Models qwen,llama,deepseek
```

仅部署一个模型时，使用`-Models qwen`（默认）、`llama`或`deepseek`。安装程序使用固定仓库版本和SHA256值，保留可恢复的`.part`文件，拒绝校验和不匹配，且从不安装Python依赖项。在重新运行安装程序前，请停止服务器，因为其DLL可能正在使用中。安装程序已语法检查并通过计划模式验证；未进行第二次完整安装，因为现有部署已下载并验证了相同的工件。

模型和运行时二进制文件有意排除在Git之外。通过安装程序获取它们，而不是提交或添加Git LFS对象。

<a id="start-switch-and-use"></a>

## 启动、切换和使用

```powershell
.\start-server.ps1 -ModelName qwen
Invoke-RestMethod http://127.0.0.1:8000/health

# Wait for model loading, then ask an English question.
python -B .\chat.py 'Explain retrieval-augmented generation in three sentences.'
python -B .\check-service.py

# Each switch stops the previous instance and waits for the selected model to be ready.
.\switch-model.ps1 llama
.\switch-model.ps1 deepseek
.\switch-model.ps1 qwen

.\stop-server.ps1
```

选择所需的切换命令；无需执行全部三个。在活跃请求期间不要切换。API 基础地址是 `http://127.0.0.1:8000/v1`，聊天页面是 `http://127.0.0.1:8000/`。其他计算机无法访问此环回服务。重启后不会自动启动。

模型 ID、生成默认值和采样配置文件位于 [models.json](models.json)。上下文、并发数、批处理大小和缓存精度在 [start-server.ps1](start-server.ps1) 中明确说明。DeepSeek 的 4096-token 默认包含推理和最终答案；Qwen/Llama 默认为 1024，推理功能关闭。这些是测试配置文件，不是等预算基准设置。

对于未来的认证端点，客户端接受 `LLM_API_KEY` 从进程环境，且从不将其写入结果日志。`LLM_BASE_URL` 可以覆盖 API 基础（包括 `/v1`）。客户端还需要在同一服务器上使用 llama.cpp 特定的 `/apply-template` 和 `/tokenize` 路由；它不是适用于每个 OpenAI 兼容提供者的通用客户端。本地默认服务器没有 API 密钥。仅设置客户端变量不会启用服务器端认证。永远不要提交 `.env`、密钥或访问令牌。

<a id="logs-and-evidence"></a>

## 日志和证据

```powershell
$info = Get-Content .\server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $info.stderr -Tail 40 -Wait
```

Ctrl+C 仅停止日志查看。切换后刷新所选日志。原始服务器输出、提示、响应和 PID 记录保留在被忽略路径下。

- [完整部署日志](DEPLOYMENT_LOG_2026-12-04.zh-CN.md)：环境、版本、下载哈希、按时间顺序的操作、测量的冒烟测试、故障排除和剩余工作。
- [模型试用环境和比较笔记](MODELS.zh-CN.md)：确切的模型身份、切换、推理预算和比较限制。
- [脱敏验证摘要](verification-summary.json)：选定的观察结果和历史状态快照，不包括提示、推理轨迹、主机用户名或访问凭证。

完整的部署日志是历史摘要。原始日志引用作为纯代码路径保留，有意不上传。主机特定路径已被替换为 `<WORKSPACE>`。新安装保留自己的二进制文件、权重和状态，这些脚本旁边；原始机器的运行服务保留在其单独的 `llm-runtime` 目录中。

<a id="remaining-application-work"></a>

## 剩余的应用工作

2048-token 证据预算、检索集成、证据-ID 验证、可点击引用映射以及正式英文对比评估仍需实现。手写证据冒烟测试无法建立检索质量或引用可靠性。不要将记录的单次请求时间解释为公平的模型排名。
