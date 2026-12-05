[English](DEPLOYMENT_LOG_2026-12-04.md) | [简体中文](DEPLOYMENT_LOG_2026-12-04.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# ResearchPilot Local LLM Deployment Log

Date: December 4, 2026 (America/Los_Angeles)

Three local text-generation models have been installed, checksum-verified, and tested on the RTX 3080. They share a llama.cpp server and run one at a time. Qwen was left active. English API smoke tests and model switching passed; ResearchPilot RAG integration and a controlled model-comparison experiment are not yet implemented.

Repository edition: host-specific paths are anonymized as `<WORKSPACE>`. Raw runtime artifacts remain local and are excluded from Git. The operational observations below are preserved from the original report.

This is a consolidated deployment record, not a verbatim terminal transcript. Original server logs, requests, responses, checksums, and source manifests are retained under this directory.

## Scope and repository baseline

- Workspace: `<WORKSPACE>`
- Runtime directory: `llm-runtime`, outside the nested ResearchPilot repository.
- Repository: https://github.com/linuslin0516/ResearchPilot/tree/Michael
- Verified commit: `3cb95c49223c0c8b7e935d3dddd2cce8b2590464`.
- At the remote check, the private GitHub Michael branch and local HEAD matched.
- Existing untracked experimental scripts/results were preserved. No ResearchPilot source changes or GitHub pushes were made for deployment.
- Work initially covered planning and read-only checks. Downloads, runtime installation, and service startup began only after explicit authorization. Llama and DeepSeek were added after a separate request.
- Project-facing trial prompts and current usage documentation are in English. Initial Qwen service tests were in Chinese and are retained as historical records.

The branch contains retrieval/full-text utilities but no complete generator integration or citation UI. Its retrieval experiment counts tokens with BGE; generation budgeting must use each generator's tokenizer. The planned 2048-token evidence budget belongs in the future RAG adapter, not in the current standalone server.

## Verified host environment

| Item | Observed value |
| --- | --- |
| Operating system | Windows 11 Home Chinese edition, build 26200 |
| GPU | NVIDIA GeForce RTX 3080 |
| GPU memory | 10240 MiB; WDDM display device |
| NVIDIA driver | 610.47 |
| System memory | Approximately 64 GB installed |
| WSL | WSL2 available; only docker-desktop listed, initially stopped |
| Standalone Ubuntu distribution | Not listed |
| Project Python | `.venv312`: Python 3.12.10 |
| PyTorch | 2.11.0+cu128; CUDA runtime 12.8 |
| PyTorch GPU detection | `torch.cuda.is_available()` returned true; device name matched RTX 3080 |
| Other detected project packages | transformers 5.26.0; sentence-transformers 6.3.0 |
| CUDA Toolkit | `nvcc` not found on PATH; no Toolkit installation performed |

The driver-reported CUDA UMD version is not proof of an installed CUDA Toolkit. The server uses packaged CUDA runtime DLLs and does not depend on the project PyTorch environment. No Python packages were installed for the local API clients; they use the standard library.

At the project-environment check, faiss-cpu, pandas, requests, FastAPI, and uvicorn were not present in the inspected environment's package metadata. No `data/vectordb` directory or `index.faiss` was found under the project data directory. These are separate prerequisites for future RAG work.

## Runtime and downloaded artifacts

Runtime: **llama.cpp b12977**, commit **1579b0254**, reporting version `1.1.1-dev`, built with Clang 22.1.8 for Windows x86_64.

Release: https://github.com/ggml-org/llama.cpp/releases/tag/b12977

| Runtime archive | SHA256 verified against release metadata |
| --- | --- |
| llama-b12977-bin-win-cuda-12.4-x64.zip | `0a95aeee1a1289fb88b982f40885d9a404a5d924d127c8f8b75e6242a24a9591` |
| cudart-llama-bin-win-cuda-12.4-x64.zip | `8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6` |

Archives remain in `downloads`; executables and matching DLLs are in `bin`. No system-wide driver, CUDA, WSL, or Docker installation was performed.

### Qwen

- Upstream: `Qwen/Qwen3-8B`.
- Official GGUF repository: https://huggingface.co/Qwen/Qwen3-8B-GGUF
- File: `Qwen3-8B-Q4_K_M.gguf`.
- Size: **5027783488 bytes**.
- Revision: `7c41481f57cb95916b40956ab2f0b139b296d974`.
- SHA256: `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785`.
- Source record: [model-source.json](model-source.json).

### Llama

- Upstream: https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct
- Community quantization: https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF
- File: `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf`.
- Size: **4920739232 bytes**.
- Quantization repository revision: `bf5b95e96dac0462e2a09145ec66cae9a3f12067`.
- SHA256: `7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c`.
- Source record: [llama-source.json](llama-source.json).

### DeepSeek

- Upstream: https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B
- Community quantization: https://huggingface.co/bartowski/DeepSeek-R1-Distill-Llama-8B-GGUF
- File: `DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf`.
- Size: **4920736608 bytes**.
- Quantization repository revision: `935d400c2ed1a29cc2a1045df25ec7998fb4dfe4`.
- SHA256: `87bcba20b4846d8dadf753d3ff48f9285d131fc95e3e0e7e934d4f20bc896f5d`.
- Source record: [deepseek-source.json](deepseek-source.json).

This is an R1-distilled checkpoint derived from Llama-3.1-8B-Base, not the complete DeepSeek-R1 model or an independent base-model family. Qwen3 uses Apache-2.0; Llama uses its community license. DeepSeek's upstream card identifies MIT licensing and the inherited Llama license. These details must remain attached to later comparisons and redistribution decisions.

## Deployment sequence and issues resolved

1. Inspected the local Michael branch and hardware without changing the environment.
2. GitHub connector reads returned 404; sandboxed Git network queries also failed. A read-only Git query outside the sandbox succeeded and verified the remote branch commit. No new credentials were requested or printed.
3. Initial WSL/CIM queries were blocked inside the sandbox. Read-only checks outside it identified Windows 11, available RAM, and the WSL2 docker-desktop distribution.
4. Selected the Windows x64 CUDA 12.4 build, retrieved official release metadata, and downloaded/extracted both runtime archives after checksum validation.
5. Downloaded the official Qwen GGUF at a fixed revision and verified its SHA256.
6. Started Qwen on loopback with 8192 context and one slot. The first startup warned that `enable_thinking` through template kwargs was deprecated in this runtime.
7. Replaced that option with `--reasoning off`, stopped the recorded instance, and restarted successfully. Increased log verbosity to capture GPU allocation evidence.
8. Sandboxed localhost HTTP checks were blocked by socket restrictions. Checks outside the sandbox succeeded without changing firewall rules or exposing the service externally.
9. Verified Qwen health, model identity, Chinese generation, streaming output, and short/long input handling. Recorded server logs and GPU samples.
10. Updated the trial workflow to English following the project's presentation requirement.
11. Downloaded and checksum-verified community Q4_K_M versions of Llama and DeepSeek. Kept all three weights on disk and retained one active GPU instance.
12. Added profile-driven startup, a verified switching script, and an English terminal client with token-budget checks and result logging.
13. Tested the sequence **Qwen -> Llama -> DeepSeek -> Qwen**. Each target passed model-ID and health checks. Llama and DeepSeek produced English supported answers and abstained on the missing-score smoke test.
14. Left Qwen running. Saved a fresh status snapshot while preparing this log.

## Current service configuration

Common settings:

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

| Profile | API model ID | Reasoning | Default total generated tokens | Temperature | Top-p |
| --- | --- | --- | ---: | ---: | ---: |
| qwen | researchpilot-qwen3-8b | Off | 1024 | 0.7 | 0.8 |
| llama | researchpilot-llama31-8b | Off | 1024 | 0.7 | 0.9 |
| deepseek | researchpilot-deepseek-r1-distill-llama-8b | On | 4096 | 0.6 | 0.95 |

Sampling values are sent by `chat.py`; the web UI or other clients may use different settings. The terminal client uses seed 42, min_p 0, top_k 20 for Qwen and 0 for the other two. Profiles are stored in [models.json](models.json).

DeepSeek reasoning is parsed into `message.reasoning_content`; its final response is in `message.content`. Its generation limit includes both. The client puts all instructions in a user message, uses the active tokenizer to check input + output + a 128-token margin against 8192, and rejects oversized requests before generation. The proposed future RAG policy may reserve a larger margin.

## Verification results

### GPU placement

| Model | Reported GPU layers | CUDA model buffer | CUDA KV buffer | Whole-card memory observation |
| --- | --- | ---: | ---: | --- |
| Qwen | 37/37 | 4455.34 MiB | 1152 MiB | 7506 MiB after initial tests; 7513 MiB at latest check |
| Llama | 33/33 | 4403.49 MiB | 1024 MiB | 7310 MiB snapshot |
| DeepSeek distill | 33/33 | 4403.49 MiB | 1024 MiB | 7414 MiB snapshot |

GPU-layer counts follow llama.cpp's logging convention. CPU-mapped buffers remain present, so this does not mean every byte used by the process resides in VRAM. Whole-card readings include Windows/desktop and other GPU activity; the snapshots are not comparable peak measurements.

### API and English smoke tests

All recorded cases below finished with `finish_reason=stop` and a nonempty final answer. Token counts are retokenized output-channel lengths, not necessarily identical to server usage counts.

| Model and case | Elapsed seconds | Final tokens | Reasoning tokens | Result |
| --- | ---: | ---: | ---: | --- |
| Qwen, dataset identification | 0.381 | 12 | 0 | The study used the QASPER dataset [E1]. |
| Llama, dataset identification | 0.239 | 17 | 0 | Based on the evidence [E1], the study used the QASPER dataset. |
| Llama, missing F1 score | 0.096 | 4 | 0 | Cannot be determined. |
| DeepSeek, dataset identification | 3.302 | 15 | 315 | The study used QASPER as the dataset. [E1] |
| DeepSeek, missing F1 score | 4.185 | 44 | 381 | Explained that the evidence does not report the score and it cannot be determined. |
| Qwen, after switch-back | 0.173 | 12 | 0 | The study used the QASPER dataset [E1]. |

These are single functional examples using handwritten evidence, different profiles, and uncontrolled cache conditions. They are not a model-quality or speed ranking. No corresponding Qwen missing-score test is recorded in this English set.

### Initial Qwen streaming checks

| Input | Prompt tokens | First content token | Total request time | Output tokens |
| --- | ---: | ---: | ---: | ---: |
| Short Chinese explanation | 34 | 0.043 s | 1.804 s | 190 |
| Longer repeated Chinese context | 4032 | 1.181 s | 2.612 s | 144 |

Both ended normally without thinking content. GPU utilization reached 98% in the sampled run. The 0.5-second sampling observed up to 7499 MiB; a later snapshot was slightly higher. These tests do not establish English long-context quality, full-window stability, or sustained throughput. See `logs/benchmark.json` (local-only record).

The built-in chat page returned HTTP 200. Llama/DeepSeek checks used non-streaming API calls; their streaming paths were not separately benchmarked.

## Latest status snapshot

Checked at **2026-12-04 01:34:24 America/Los_Angeles** (09:34:24 UTC):

```text
Health          ok
Active model    researchpilot-qwen3-8b
PID             173392
Listener        127.0.0.1:8000
GPU memory      7513 / 10240 MiB
C drive free    22421245952 bytes (approximately 20.9 GiB)
```

This is a point-in-time record; process IDs and memory usage change after restart. Machine-readable snapshot: `logs/deployment-status-2026-12-04.json` (local-only record).

## Operating commands

Open Windows Terminal or PowerShell:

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

Only execute the desired switch command, not all three unless deliberately testing switching. `switch-model.ps1` verifies the target's size and SHA256 before stopping the active instance, checks the recorded process path before termination, starts the target, and waits up to 90 seconds for the expected model ID and healthy API. A failed startup is reported; automatic rollback is not implemented.

Chat page: http://127.0.0.1:8000/

To follow the active terminal log:

```powershell
$info = Get-Content .\server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $info.stderr -Tail 40 -Wait
```

Ctrl+C exits log viewing, not the model service. After switching, rerun the commands to select the new log. The service has no automatic startup or process supervisor, and it is reachable only on this machine's loopback interface.

## Files created or updated

| Path | Purpose |
| --- | --- |
| `bin/` | Runtime executables and CUDA DLLs |
| `downloads/` | Verified runtime archives |
| `models/` | Three GGUF weights |
| `runtime-source.json` | Runtime release URLs and digests |
| `model-source.json`, `llama-source.json`, `deepseek-source.json` | Pinned model sources, sizes and hashes |
| `models.json` | Trial profiles and model aliases |
| `start-server.ps1` | Profile-aware hidden background startup |
| `stop-server.ps1` | Stop recorded server after process-path verification |
| `switch-model.ps1` | Verified one-at-a-time switching and readiness checks |
| `chat.py` | English-first API client, token checks, raw result logging |
| `check-service.py` | Active-model smoke-test wrapper |
| `benchmark-service.py` | Original Qwen-specific streaming/GPU test |
| `server-process.json` | Current model, PID and log paths |
| `README.md` | Original deployment instructions with link to current playground guide |
| `MODELS.md` | English usage and experiment notes |
| `logs/` | Service output, checksums, API results and status snapshots |

Historical evidence includes `logs/smoke-test.json` (original Chinese Qwen test), `logs/benchmark.json`, `logs/chat-*.json`, `logs/server-*.stderr.log`, and `logs/server-*.stdout.log`. Model-download verification records for the additions are `logs/llama-download-verification.txt` and `logs/deepseek-download-verification.txt`. `logs/checksums.txt` covers the original Qwen/runtime artifacts. Detailed logs can contain prompt and response text.

## Remaining work

- Restore or locate the vector indexes and complete the ResearchPilot dependency environment.
- Implement the generator adapter, per-model token budgets, evidence selection, citation validation, and clickable source UI.
- Add English end-to-end RAG cases, including missing/conflicting evidence and citation-support checks.
- Design a controlled experiment before drawing model comparisons. Separate recommended-profile trials from equal-budget trials; report reasoning and final tokens, cache/warmup policy, time to first answer, total time and peak memory.
- Preserve the exact DeepSeek distill name and shared Llama ancestry in reporting. Community and official quantization pipelines are another difference to document.
- Test sustained workloads, near-limit contexts and failure recovery as needed.
- Consider GCP only after the local RAG workflow is validated. No cloud resources or remote exposure have been configured.
