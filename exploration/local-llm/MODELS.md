[English](MODELS.md) | [简体中文](MODELS.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# Local model playground

All models use the same llama.cpp b12977 CUDA 12.4 runtime, loopback endpoint, 8192-token context, one slot, FP16 KV cache and Q4_K_M weights. Only one model is loaded at a time.

| Key | Exact upstream model | Quantization publisher | Thinking | Default total generation budget |
| --- | --- | --- | --- | --- |
| qwen | Qwen/Qwen3-8B | Qwen (official GGUF) | Off | 1024 |
| llama | meta-llama/Llama-3.1-8B-Instruct | bartowski (community GGUF) | Off | 1024 |
| deepseek | deepseek-ai/DeepSeek-R1-Distill-Llama-8B | bartowski (community GGUF) | On | 4096 |

DeepSeek here is an R1-distilled model based on Llama-3.1-8B-Base, not the full 671B R1 model and not an independent base-model family. Report the exact checkpoint name in experiments. Its upstream model card also identifies the inherited Llama license; do not describe it as having only an unrestricted MIT license.

Sources:
- https://huggingface.co/Qwen/Qwen3-8B-GGUF
- https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct
- https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF
- https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B
- https://huggingface.co/bartowski/DeepSeek-R1-Distill-Llama-8B-GGUF

Pinned revisions and SHA256 values are in `model-source.json`, `llama-source.json`, and `deepseek-source.json`. The latter two models each occupy about 4.92 GB on disk. All three remain installed when switching.

## Switch and ask a question

Run in PowerShell from the repository root:

```powershell
Set-Location deployment/local-llm
& .\switch-model.ps1 llama
python -B .\chat.py 'Explain retrieval-augmented generation in English in three sentences.'

& .\switch-model.ps1 deepseek
python -B .\chat.py 'Answer in English. Evidence: [E1] The study evaluated its system on QASPER. Which dataset was used? Cite the evidence ID.'

& .\switch-model.ps1 qwen
python -B .\chat.py --check
```

The switch verifies the target file, stops the recorded server, starts the requested model, and waits for its health and model ID. Do not switch during an active request. A failed startup leaves the service unavailable; read its log and switch back to a known working model. Starting a second instance is rejected if port 8000 is occupied.

Use `start-server.ps1 -ModelName llama` when the service is stopped. The default is qwen. Use `stop-server.ps1` to stop the active instance. There is no automatic startup after a Windows restart.

The built-in chat page is at http://127.0.0.1:8000/. The page uses the currently loaded model. For reproducible trials, prefer the terminal client: UI defaults may differ from `models.json`.

## API

Base URL: `http://127.0.0.1:8000/v1`

Model IDs:
- `researchpilot-qwen3-8b`
- `researchpilot-llama31-8b`
- `researchpilot-deepseek-r1-distill-llama-8b`

Inspect `/v1/models` to identify the active model. The server is local-only and not exposed to other computers. `chat.py` discovers the model automatically, uses the matching trial settings, and saves full requests/responses in `logs/chat-*.json`.

DeepSeek uses a user message containing all instructions, temperature 0.6 and top_p 0.95. Its reasoning is parsed into `message.reasoning_content`; the final answer is `message.content`. A 4096-token generation budget includes reasoning and the final answer. Long reasoning can exhaust the budget before an answer is produced. Input plus output must fit inside the 8192-token context; the client checks this with the active model's tokenizer and a 128-token margin.

## What these trials do and do not establish

These are API and GPU smoke tests, not a quality benchmark or a completed RAG application. Handwritten evidence does not test retrieval. Later comparisons should:

1. Freeze the English questions and retrieved evidence, including unanswerable and conflicting-evidence cases.
2. Fix runtime, quantization class, context and concurrency; document quantizer/revision differences.
3. Report recommended-profile trials separately from equal-total-token or equal-latency-budget trials.
4. Count reasoning and final output separately. Retokenized channel counts may differ from server usage because of template/control tokens.
5. Measure final-answer time as well as first reasoning/first answer token times, GPU memory and total generated tokens.
6. Evaluate factual correctness, citation support and abstention, not just English fluency.
7. Use development data for tuning, reserve test data, and repeat stochastic trials.

For an equal total output cap, pass `--max-tokens 1024` to `chat.py` for every model. Mark truncated DeepSeek responses as budget exhaustion rather than silently increasing its allowance. Equal token counts across different tokenizers do not represent identical text lengths or compute.

## Deployment verification

All three checkpoints passed English API checks and SHA256 verification. The switch sequence Qwen -> Llama -> DeepSeek -> Qwen completed successfully; Qwen was left running. The built-in web page returned HTTP 200. Llama and DeepSeek both reported 33/33 GPU layers, a 4403.49 MiB CUDA model buffer and a 1024 MiB KV buffer. Observed whole-card memory snapshots were 7310 MiB for Llama and 7414 MiB for DeepSeek, including desktop usage; these are not peak measurements.

For the single handwritten QASPER evidence question, Llama returned a supported English answer, and DeepSeek returned a supported final answer with a separate reasoning channel (315 retokenized reasoning tokens, 15 final tokens). Both also answered that an absent F1 score could not be determined. These checks establish basic functionality only, not general citation reliability or comparative quality. Raw results are in `logs/chat-*.json`.

## Viewing logs

```powershell
$info = Get-Content .\server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $info.stderr -Tail 40 -Wait
```

Ctrl+C stops log viewing only. `server-process.json` records the active profile, PID and log paths. `check-service.py` now delegates to the English-first client and checks whichever model is active. `benchmark-service.py` is a Qwen-specific legacy test; use `chat.py --check` for the three-model playground.
