[English](DEPLOYMENT_LOG_2026-12-04.md) | [简体中文](DEPLOYMENT_LOG_2026-12-04.zh-CN.md)

> 历史探索文档：状态、结果及旧路径按记录时点保留。当前部署请参阅[部署指南](../../deployment/README.zh-CN.md)。

# ResearchPilot本地大语言模型部署日志

日期：2026年12月4日（美国/洛杉矶）

已安装了三个本地文本生成模型，进行了校验和验证并测试在RTX 3080 上运行。它们共享一个llama.cpp服务器，一次只运行一个。Qwen保持激活状态。英文API冒烟测试和模型切换已通过；ResearchPilotRAG集成和一个受控的模型对比实验尚未实现。

仓库版本：主机特定路径被匿名化为`<WORKSPACE>`。原始运行时产物仍保留在本地，未纳入Git。以下操作观察来自原始报告。

这是一份汇总的部署记录，不是逐字的终端转录。原始服务器日志、请求、响应、校验和和源清单均保留在此目录下。

## 范围和仓库基线

- 工作空间：`<WORKSPACE>`
- 运行目录：`llm-runtime`，位于嵌套的ResearchPilot仓库之外。
- 仓库：https://github.com/linuslin0516/ResearchPilot/tree/Michael
- 已验证提交：`3cb95c49223c0c8b7e935d3dddd2cce8b2590464`。
- 在远程检查时，私有GitHub Michael分支和本地HEAD匹配。
- 保留了现有的未跟踪的实验脚本/结果。部署过程中未对ResearchPilot源代码进行更改或向GitHub推送。
- 工作最初涵盖了计划和只读检查。下载、运行时安装和服务启动仅在明确授权后才开始。Llama和DeepSeek是在单独请求后添加的。
- 面向项目的试用提示和当前使用文档是英文的。初始Qwen服务测试是中文的，作为历史记录保留。

该分支包含检索/全文工具，但没有完整的生成器集成或引用用户界面。其检索实验使用BGE计数标记；生成预算必须使用每个生成器的分词器。计划的2048标记证据预算应属于未来的RAG适配器，而不是当前的独立服务器。

| 项目 | 观察值 |
| --- | --- |
| 操作系统 | Windows 11 家庭中文版，版本 26200 |
| GPU | NVIDIA GeForce RTX 3080 |
| GPU内存 | 10240 MiB；WDDM显示设备 |
| NVIDIA驱动 | 610.47 |
| 系统内存 | 大约 64 GB 已安装 |
| WSL | WSL2 可用；仅列出 docker-desktop，初始状态为停止 |
| 独立Ubuntu发行版 | 未列出 |
| 项目Python | `.venv312`: Python 3.12.10 |
| PyTorch | 2.11.0+cu128；CUDA运行时 12.8 |
| PyTorch GPU检测 | `torch.cuda.is_available()` 返回 true；设备名称匹配 RTX 3080 |
| 其他检测到的项目包 | transformers 5.26.0；sentence-transformers 6.3.0 |
| CUDA Toolkit | `nvcc` 未在 PATH 中找到；未执行 Toolkit 安装 |

驱动报告的 CUDA UMD 版本不能证明已安装 CUDA Toolkit。服务器使用打包的 CUDA 运行时 DLL，并不依赖项目 PyTorch 环境。未为本地 API 客户端安装任何 Python 包；它们使用标准库。

在项目环境检查中，faiss-cpu、pandas、requests、FastAPI 和 uvicorn 未在检查的环境包元数据中出现。在项目数据目录下未找到 `data/vectordb` 目录或 `index.faiss`。这些是未来 RAG 工作的独立前提条件。

## 运行时和下载的工件

运行时：**llama.cpp b12977**，提交 **1579b0254**，报告版本 `1.1.1-dev`，使用 Clang 22.1.8 编译用于 Windows x86_64.

发布版本：https://github.com/ggml-org/llama.cpp/releases/tag/b12977

| 运行时归档 | SHA256 对比发布元数据验证 |
| --- | --- |
| llama-b12977-bin-win-cuda-12.4-x64.zip | `0a95aeee1a1289fb88b982f40885d9a404a5d924d127c8f8b75e6242a24a9591` |
| cudart-llama-bin-win-cuda-12.4-x64.zip | `8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6` |

归档文件仍保留在 `downloads`；可执行文件和匹配的 DLL 文件位于 `bin`。未执行系统级驱动、CUDA、WSL 或 Docker 安装。

### Qwen

- 上游：`Qwen/Qwen3-8B`。
- 官方 GGUF 仓库：https://huggingface.co/Qwen/Qwen3-8B-GGUF
- 文件：`Qwen3-8B-Q4_K_M.gguf`。
- 大小：**5027783488 字节**。
- 版本：`7c41481f57cb95916b40956ab2f0b139b296d974`。
- SHA256：`d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785`。
- 源记录：[model-source.json](model-source.json)。

### Llama

- 上游：https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct
- 社区量化：https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF
- 文件：`Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf`。
- 大小：**4920739232 字节**。
- 量化仓库版本：`bf5b95e96dac0462e2a09145ec66cae9a3f12067`。
- SHA256：`7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c`。
- 源记录：[llama-source.json](llama-source.json)。

### DeepSeek

- 上游：https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B
- 社区量化：https://huggingface.co/bartowski/DeepSeek-R1-Distill-Llama-8B-GGUF
- 文件：`DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf`。
- 大小：**4920736608 字节**。
- 量化仓库版本：`935d400c2ed1a29cc2a1045df25ec7998fb4dfe4`。
- SHA256：`87bcba20b4846d8dadf753d3ff48f9285d131fc95e3e0e7e934d4f20bc896f5d`。
- 源记录：[deepseek-source.json](deepseek-source.json)。

这是一个 R1-distilled 检查点，源自 Llama-3.1-8B-Base，不是完整的 DeepSeek-R1 模型或一个独立的基础模型家族。Qwen3 使用 Apache-2.0 许可证；Llama 使用其社区许可证。DeepSeek 的上游卡片标识 MIT 许可证和继承的 Llama 许可证。这些细节必须保留在后续的比较和分发决策中。

## 部署顺序和已解决的问题

1. 检查了本地的Michael分支和硬件，未更改环境。
2. GitHub连接器读取返回了404；沙箱化的Git网络查询也失败了。在沙箱外进行只读的Git查询成功并验证了远程分支提交。未请求或打印新的凭据。
3. 初始的WSL/CIM查询在沙箱内被阻止。在沙箱外进行只读检查时，识别到了Windows 11, 可用RAM，以及WSL2 docker-desktop发行版。
4. 选择了Windows x64 CUDA 12.4 构建版本，获取了官方发布元数据，并在校验哈希值后下载并提取了两个运行时存档。
5. 下载了官方的Qwen GGUF并在固定版本上验证了其SHA256.
6. 以回环模式启动了Qwen，使用8192 上下文和一个槽位。首次启动时警告说`enable_thinking` 通过模板kwargs的方式在该运行时中已弃用。
7. 将该选项替换为`--reasoning off`，停止了记录的实例，并成功重启。增加了日志的详细程度以捕获GPU分配的证据。
8. 沙箱内的本地主机HTTP检查被套接字限制阻止。在沙箱外进行检查时成功，且未更改防火墙规则或对外暴露服务。
9. 验证了Qwen的健康状况、模型身份、中文生成、流式输出以及短/长输入处理。记录了服务器日志和GPU样本。
10. 根据项目的展示要求，将试用工作流程更新为英文。
11. 下载并校验了社区版的Q4_K_M版本的Llama和DeepSeek。将所有三个权重保留在磁盘上，并保留了一个活跃的GPU实例。
12. 添加了基于配置文件的启动、经过验证的切换脚本以及带有令牌预算检查和结果日志记录的英文终端客户端。
13. 测试了序列 **Qwen -> Llama -> DeepSeek -> Qwen**。每个目标都通过了模型ID和健康检查。Llama和DeepSeek生成了支持英文的回答，并在缺失分数的冒烟测试中明确表示无法确定。
14. 保持Qwen运行。在准备此日志时保存了一个新鲜的状态快照。

## 当前服务配置

通用设置：

```text
Host                     127.0.0.1
Port                     8000
API base                 http://127.0.0.1:8000/v1
Context                  8192 tokens
Parallel slots           1
Requested GPU layers     99 (actual offload verified in logs)
Flash Attention          on
Logical batch            512
Physical microbatch      128
K/V cache precision      f16 / f16
Chat template            Model metadata, Jinja enabled
Startup                  Manual; hidden background process
```

| 信息 | API 模型 ID | 推理 | 默认生成 token 上限 | 温度 | Top-p |
| --- | --- | --- | ---: | ---: | ---: |
| qwen | researchpilot-qwen3-8b | 关闭 | 1024 | 0.7 | 0.8 |
| llama | researchpilot-llama31-8b | 关闭 | 1024 | 0.7 | 0.9 |
| deepseek | researchpilot-deepseek-r1-distill-llama-8b | 开启 | 4096 | 0.6 | 0.95 |

采样值由 `chat.py` 发送；网页界面或其他客户端可能使用不同的设置。终端客户端使用种子 42,、min_p 0,、top_k 20 用于 Qwen，而其他两个模型使用 0。配置文件存储在 [models.json](models.json)。

DeepSeek 推理被解析为 `message.reasoning_content`；其最终响应位于 `message.content`。其生成限制包括两者。客户端将所有指令放入用户消息中，使用当前的分词器检查输入 + 输出 + 一个 128-token 边界，与 8192, 进行比较，并在生成前拒绝过大请求。提议的未来 RAG 策略可能会保留更大的边界。

## 验证结果

### GPU 层加载

| 模型 | 报告的 GPU 层 | CUDA 模型缓冲区 | CUDA KV 缓冲区 | 整卡内存观察 |
| --- | --- | ---: | ---: | --- |
| Qwen | 37/37 | 4455.34 MiB | 1152 MiB | 初始测试后 7506 MiB；最新检查时为 7513 MiB |
| Llama | 33/33 | 4403.49 MiB | 1024 MiB | 7310 MiB 快照 |
| DeepSeek distill | 33/33 | 4403.49 MiB | 1024 MiB | 7414 MiB 快照 |

GPU 层计数遵循 llama.cpp 的日志惯例。CPU 映射的缓冲区仍然存在，因此这并不意味着进程使用的每个字节都位于 VRAM 中。整卡读数包括 Windows/桌面和其他 GPU 活动；快照不是可比较的峰值测量。

### API 和英文冒烟测试

以下所有记录的案例均以 `finish_reason=stop` 结束，并且最终答案非空。令牌计数是重新分词的输出通道长度，不一定与服务器使用计数相同。

| 模型和案例 | 耗时秒数 | 最终标记 | 推理标记 | 结果 |
| --- | ---: | ---: | ---: | --- |
| Qwen，数据集识别 | 0.381 | 12 | 0 | 该研究使用了QASPER数据集 [E1]。 |
| Llama，数据集识别 | 0.239 | 17 | 0 | 根据证据 [E1]，该研究使用了QASPER数据集。 |
| Llama，缺少F1分数 | 0.096 | 4 | 0 | 无法确定。 |
| DeepSeek，数据集识别 | 3.302 | 15 | 315 | 该研究使用QASPER作为数据集。[E1] |
| DeepSeek，缺少F1分数 | 4.185 | 44 | 381 | 解释了证据中未报告分数，因此无法确定。 |
| Qwen，切换后 | 0.173 | 12 | 0 | 该研究使用了QASPER数据集 [E1]。 |

这些是使用手写证据、不同配置文件和不受控缓存条件的单功能示例。它们不是模型质量或速度排名。此英文数据集中没有记录相应的Qwen缺失分数测试。

### 初始Qwen流式检查

| 输入 | 提示标记 | 第一个内容标记 | 总请求时间 | 输出标记 |
| --- | ---: | ---: | ---: | ---: |
| 简短中文解释 | 34 | 0.043 秒 | 1.804 秒 | 190 |
| 更长的重复中文上下文 | 4032 | 1.181 秒 | 2.612 秒 | 144 |

两者均正常结束，没有思考内容。在采样运行中，GPU利用率达到了98%。在0.5秒的采样中观察到高达7499 MiB；稍后的快照略高一些。这些测试并未建立英文长上下文质量、全窗口稳定性或持续吞吐量。参见`logs/benchmark.json`（仅限本地记录）。

内置聊天页面返回HTTP 200。Llama/DeepSeek检查使用了非流式API调用；其流式路径未单独进行基准测试。

## 最新状态快照

检查时间：**2026-12-04 01:34:24 America/Los_Angeles**（09:34:24 UTC）：

```text
Health          ok
Active model    researchpilot-qwen3-8b
PID             173392
Listener        127.0.0.1:8000
GPU memory      7513 / 10240 MiB
C drive free    22421245952 bytes (approximately 20.9 GiB)
```

这是一个时间点记录；重启后进程ID和内存使用情况会变化。机器可读快照：`logs/deployment-status-2026-12-04.json`（仅限本地记录）。

## 操作命令

打开Windows终端或PowerShell：

```powershell
Set-Location '<WORKSPACE>\llm-runtime'

# Choose one model. Do not switch during an active request.
.\switch-model.ps1 qwen
.\switch-model.ps1 llama
.\switch-model.ps1 deepseek

# Ask the currently loaded model an English question.
python -B .\chat.py 'Explain retrieval-augmented generation in English in three sentences.'

# Verify current service.
python -B .\check-service.py
Invoke-RestMethod http://127.0.0.1:8000/health

# Stop the service.
.\stop-server.ps1

# Start after a shutdown/reboot, when no instance is running.
.\start-server.ps1 -ModelName qwen
```

仅执行所需的切换命令，除非有意测试切换，否则不要执行所有三个命令。`switch-model.ps1` 在停止活动实例之前验证目标的大小和 SHA256，在终止前检查记录的进程路径，启动目标，并等待最多 90 秒以获取预期的模型 ID 和健康的 API。启动失败会报告；未实现自动回滚。

聊天页面：http://127.0.0.1:8000/

要跟踪活动终端日志：

```powershell
$info = Get-Content .\server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $info.stderr -Tail 40 -Wait
```

Ctrl+C 退出日志查看，而不是模型服务。切换后重新运行命令以选择新的日志。该服务没有自动启动或进程监督器，且仅在本机的环回接口上可访问。

## 创建或更新的文件

| 路径 | 用途 |
| --- | --- |
| `bin/` | 运行时可执行文件和 CUDA DLLs |
| `downloads/` | 验证的运行时归档文件 |
| `models/` | 三个 GGUF 权重 |
| `runtime-source.json` | 运行时发布 URL 和摘要 |
| `model-source.json`, `llama-source.json`, `deepseek-source.json` | 固定的模型源、大小和哈希 |
| `models.json` | 试用配置文件和模型别名 |
| `start-server.ps1` | 配置文件感知的隐藏后台启动 |
| `stop-server.ps1` | 在进程路径验证后停止记录的服务器 |
| `switch-model.ps1` | 验证的逐个切换和就绪检查 |
| `chat.py` | 英文优先的 API 客户端、令牌检查、原始结果日志 |
| `check-service.py` | 活动模型冒烟测试包装器 |
| `benchmark-service.py` | 原始 Qwen 特定的流式 / GPU 测试 |
| `server-process.json` | 当前模型、PID 和日志路径 |
| `README.md` | 原始部署说明及链接到当前试用环境指南 |
| `MODELS.md` | 英文使用说明和实验笔记 |
| `logs/` | 服务输出、校验和、API 结果和状态快照 |

历史证据包括 `logs/smoke-test.json`（原始中文 Qwen 测试）、`logs/benchmark.json`、`logs/chat-*.json`、`logs/server-*.stderr.log` 和 `logs/server-*.stdout.log`。新增内容的模型下载验证记录为 `logs/llama-download-verification.txt` 和 `logs/deepseek-download-verification.txt`。`logs/checksums.txt` 覆盖原始 Qwen / 运行时工件。详细日志可能包含提示和响应文本。

## 剩余工作

- 恢复或定位向量索引，完成ResearchPilot依赖环境。
- 实现生成器适配器，按模型令牌预算、证据选择、引用验证和可点击来源UI。
- 添加英文端到端RAG案例，包括缺失/冲突证据和引用支持检查。
- 在进行模型比较前设计受控实验。将推荐配置的试验与等预算试验分开；报告推理和最终令牌，缓存/预热策略，首次回答时间，总时间和峰值内存。
- 在报告中保留DeepSeek蒸馏名称和共享Llama血统的精确性。社区和官方量化流水线是另一个需要记录的差异。
- 按需测试持续工作负载、接近极限的上下文和故障恢复。
- 仅在本地RAG工作流程验证后考虑GCP。未配置任何云资源或远程暴露。
