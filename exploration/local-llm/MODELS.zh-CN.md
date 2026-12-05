[English](MODELS.md) | [简体中文](MODELS.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

<a id="local-model-playground"></a>

# 本地模型试用环境
所有模型使用相同的 llama.cpp b12977 CUDA 12.4 运行时、环回端点、8192-token 上下文、单槽位、FP16 KV 缓存和 Q4_K_M 权重。每次仅加载一个模型。

| 关键 | 精确上游模型 | 量化发布者 | 思考 | 默认总生成预算 |
| --- | --- | --- | --- | --- |
| qwen | Qwen/Qwen3-8B | Qwen（官方 GGUF） | 关闭 | 1024 |
| llama | meta-llama/Llama-3.1-8B-Instruct | bartowski（社区 GGUF） | 关闭 | 1024 |
| deepseek | deepseek-ai/DeepSeek-R1-Distill-Llama-8B | bartowski（社区 GGUF） | 开启 | 4096 |

DeepSeek 这里是一个基于 Llama-3.1-8B-Base 的 R1-distilled 模型，不是完整的 671B R1 模型，也不是一个独立的基础模型家族。在实验中报告确切的检查点名称。其上游模型卡也标识了继承的 Llama 许可证；不要描述为仅具有无限制的 MIT 许可证。

来源：
- https://huggingface.co/Qwen/Qwen3-8B-GGUF
- https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct
- https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF
- https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B
- https://huggingface.co/bartowski/DeepSeek-R1-Distill-Llama-8B-GGUF

固定修订版本和SHA256值位于`model-source.json`、`llama-source.json`和`deepseek-source.json`中。后两个模型每个在磁盘上占用约4.92 GB。切换时，这三个模型都会保持安装状态。

<a id="switch-and-ask-a-question"></a>

## 切换并提问

从仓库根目录在 PowerShell 中运行：

```powershell
Set-Location deployment/local-llm
& .\switch-model.ps1 llama
python -B .\chat.py 'Explain retrieval-augmented generation in English in three sentences.'

& .\switch-model.ps1 deepseek
python -B .\chat.py 'Answer in English. Evidence: [E1] The study evaluated its system on QASPER. Which dataset was used? Cite the evidence ID.'

& .\switch-model.ps1 qwen
python -B .\chat.py --check
```

切换操作会验证目标文件，停止已记录的服务器，启动请求的模型，并等待其健康状态和模型 ID。在活跃请求期间不要切换。启动失败会导致服务不可用；请阅读其日志并切换回已知的正常工作模型。如果端口8000被占用，将拒绝启动第二个实例。

当服务停止时使用`start-server.ps1 -ModelName llama`。默认值为 qwen。使用`stop-server.ps1`停止当前实例。Windows 重启后不会自动启动。

内置聊天页面位于http://127.0.0.1:8000/。该页面使用当前加载的模型。为了可重复的试验，建议使用终端客户端：UI 默认值可能与`models.json`不同。

## API

基础 URL：`http://127.0.0.1:8000/v1`

模型 ID：
- `researchpilot-qwen3-8b`
- `researchpilot-llama31-8b`
- `researchpilot-deepseek-r1-distill-llama-8b`

检查 `/v1/models` 以确定当前模型。服务器仅限本地使用，不会暴露给其他计算机。`chat.py` 会自动发现模型，使用匹配的试验设置，并在 `logs/chat-*.json` 中保存完整的请求/响应。

DeepSeek 使用包含所有指令的用户消息，温度 0.6 和 top_p 0.95。其推理过程被解析为 `message.reasoning_content`；最终答案为 `message.content`。一个 4096-token 生成预算包括推理和最终答案。较长的推理可能在答案生成之前就耗尽预算。输入加上输出必须适合在 8192-token 上下文中；客户端使用当前模型的分词器和一个 128-token 边距来检查这一点。

<a id="what-these-trials-do-and-do-not-establish"></a>

## 这些试验做了什么以及没有做什么

这些是 API 和 GPU 的冒烟测试，而不是质量基准或完整的 RAG 应用程序。手写证据不会测试检索。后续的比较应：

1. 冻结英文问题和检索到的证据，包括无法回答和冲突证据的情况。
2. 固定运行时、量化类、上下文和并发；记录量化器/修订差异。
3. 将推荐配置的试验与相同总 token 数或相同延迟预算的试验分开报告。
4. 分别统计推理和最终输出。由于模板/控制 token，重分词通道计数可能与服务器使用情况不同。
5. 测量最终答案时间，以及首次推理/首次答案 token 时间、GPU 内存和生成的总 token 数。
6. 评估事实正确性、引用支持和拒答，而不仅仅是英文流畅性。
7. 使用开发数据进行调优，保留测试数据，并重复随机试验。

对于相同的总输出限制，将 `--max-tokens 1024` 传递给 `chat.py` 的每个模型。将截断的 DeepSeek 响应标记为预算耗尽，而不是静默增加其配额。不同分词器之间的相同 token 数量并不代表相同的文本长度或计算量。

<a id="deployment-verification"></a>

## 部署验证

所有三个检查点均通过了英文API检查和SHA256验证。切换序列Qwen -> Llama -> DeepSeek -> Qwen成功完成；Qwen仍在运行。内置网页返回了HTTP 200. Llama和DeepSeek均报告了33/33 GPU层，一个4403.49 MiB CUDA模型缓冲区和一个1024 MiB KV缓冲区。观察到的整卡内存快照为Llama的7310 MiB和DeepSeek的7414 MiB，包括桌面使用情况；这些并非峰值测量值。

对于单个手写QASPER证据问题，Llama返回了一个支持的英文答案，而DeepSeek返回了一个支持的最终答案，并有一个单独的推理通道（315 重新分词的推理 tokens，15 最终令牌）。两者均表示无法确定缺失的F1 分数。这些检查仅验证了基本功能，而不是一般引用可靠性或比较质量。原始结果位于`logs/chat-*.json`。

<a id="viewing-logs"></a>

## 查看日志

```powershell
$info = Get-Content .\server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $info.stderr -Tail 40 -Wait
```

Ctrl+C仅停止日志查看。`server-process.json` 记录了当前配置文件、PID和日志路径。`check-service.py` 现在委托给以英文为先的客户端，并检查当前活动的模型。`benchmark-service.py` 是Qwen特定的旧版测试；使用`chat.py --check` 进行三模型试用环境测试。
