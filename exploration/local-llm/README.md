[English](README.md) | [简体中文](README.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# Local LLM deployment

Reproducible Windows x64 deployment for Qwen3-8B, Llama-3.1-8B-Instruct, and DeepSeek-R1-Distill-Llama-8B on an RTX 3080 10 GB. One model runs at a time using llama.cpp b12977 with CUDA 12.4 runtime DLLs. The tested context is 8192 tokens, with a single generation slot.

This directory contains deployment scripts, model manifests, an English API client, and the complete deployment history. The repository-level [RAG adapter](../implementations/researchpilot/rag.py) and [Streamlit UI](../implementations/rag_app.py) now use this service. See the [live RAG acceptance report](../docs/RAG_ACCEPTANCE_2026-12-04.md) for results, startup commands and limitations. The deployment log below is a historical record; its earlier pending items are not the current RAG status.

## Prerequisites

- Windows x64, PowerShell, curl.exe, and an NVIDIA GPU with a compatible driver.
- Python 3.10+ for the standard-library API client; no pip packages are needed for this client.
- Approximately 20 GB of free disk space for all three models, runtime archives and extracted binaries, plus headroom.
- Review the upstream licenses linked in [MODELS.md](MODELS.md). Llama and DeepSeek GGUF files are community quantizations; only the Qwen GGUF is published by the original model vendor.

No CUDA Toolkit, WSL, Docker, system-wide Python changes or cloud resources are required for this deployment path.

## Install

From the repository root in PowerShell:

```powershell
Set-Location deployment/local-llm

# Inspect exact pinned download URLs and hashes without making changes.
.\install.ps1 -Models qwen,llama,deepseek -Plan

# Downloads and verifies the runtime and selected model weights; does not start a service.
.\install.ps1 -Models qwen,llama,deepseek
```

For only one model, use `-Models qwen` (the default), `llama`, or `deepseek`. The installer uses pinned repository revisions and SHA256 values, retains resumable `.part` files, rejects checksum mismatches, and never installs Python dependencies. Stop the server before rerunning the installer because its DLLs may be in use. The installer has been syntax-checked and its plan mode verified; a second full installation was not performed because the existing deployment already downloaded and verified the same artifacts.

Model and runtime binaries are intentionally excluded from Git. Fetch them through the installer rather than committing them or adding Git LFS objects.

## Start, switch and use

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

Choose the desired switch command; no need to execute all three. Do not switch during an active request. The API base is `http://127.0.0.1:8000/v1`, and the chat page is `http://127.0.0.1:8000/`. Other computers cannot access this loopback service. There is no automatic startup after a reboot.

Model IDs, generation defaults and sampling profiles are in [models.json](models.json). Context, concurrency, batch size and cache precision are explicit in [start-server.ps1](start-server.ps1). DeepSeek's 4096-token default includes reasoning and the final answer; Qwen/Llama default to 1024 with thinking disabled. These are trial profiles, not equal-budget benchmark settings.

For future authenticated endpoints, the client accepts `LLM_API_KEY` from the process environment and never writes it to result logs. `LLM_BASE_URL` can override the API base (including `/v1`). The client also needs llama.cpp-specific `/apply-template` and `/tokenize` routes on the same server; it is not a generic client for every OpenAI-compatible provider. The local default server has no API key. Setting the client variable alone does not enable server-side authentication. Never commit `.env`, keys or access tokens.

## Logs and evidence

```powershell
$info = Get-Content .\server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $info.stderr -Tail 40 -Wait
```

Ctrl+C stops log viewing only. Refresh the selected log after switching. Raw server output, prompts, responses and PID records stay local under ignored paths.

- [Complete deployment log](DEPLOYMENT_LOG_2026-12-04.md): environment, versions, download hashes, chronological actions, measured smoke tests, troubleshooting, and remaining work.
- [Model playground and comparison notes](MODELS.md): exact model identities, switching, reasoning budgets and comparison limits.
- [Sanitized verification summary](verification-summary.json): selected observed outcomes and the historical status snapshot, without prompts, reasoning traces, host usernames or access credentials.

The full deployment log is a historical summary. Original raw-log references are retained as plain code paths and are intentionally not uploaded. Host-specific paths have been replaced by `<WORKSPACE>`. Fresh installations keep their own binaries, weights and state beside these scripts; the original machine's running service remains in its separate `llm-runtime` directory.

## Remaining application work

The 2048-token evidence budget, retrieval integration, evidence-ID validation, clickable citation mapping and formal English comparison evaluation remain to be implemented. Handwritten-evidence smoke tests do not establish retrieval quality or citation reliability. Do not interpret the recorded single-request timings as a fair model ranking.
