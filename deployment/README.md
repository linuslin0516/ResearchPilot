[English](README.md) | [简体中文](README.zh-CN.md)

# Final deployment: Group A

This directory can be copied out of the repository and run independently. It does not import `exploration/` or require data-building scripts. `backend/researchpilot/` contains the selected RAG; `frontend/app.py` is the existing Streamlit UI adapted to this one pipeline. There is no new REST API in this reorganization.

## Fixed behavior

- Data-v2, `section-384-hdremb`, `BAAI/bge-base-en-v1.5`.
- Focused hybrid recall, deduplication, at most 48 CrossEncoder candidates → at most 24 chunks.
- Original Group A generation prompt; no itemized-answer checklist, planner LLM, or LLM audit.
- Evidence budget 4096 including headers; output cap 1024; temperature 0.2; context accounting 8192 with 128-token reserve.
- Abstract dense is optional and defaults off. Title/abstract lexical recall remains active.
- Embedding and `BAAI/bge-reranker-base` execute on CPU with four threads by default, matching the experiment. Qwen3-8B Q4_K_M is served separately on GPU.

## RAG process and streaming answers

The English frontend displays live recall, reranking and evidence-packing stages, then streams actual Qwen text deltas. After completion, **Explore the RAG process** shows recalled chunks and their original text, recall routes, cross-encoder scores, score ranks, coverage-aware selection order, budget exclusions, evidence actually sent to Qwen, and final cited IDs. A JSON trace export is available. Retrieval finishes before answer streaming begins.

Scores and selection order are different: Group A preserves question-fragment and matched-paper coverage before filling the 24-chunk limit. A relevance score does not prove factual support. The 4,096-token budget can leave fewer than 24 chunks in the final prompt. The generation prompt and sampling limits are unchanged; the frontend uses SSE, while existing CLI callers retain synchronous output. Incomplete, truncated, or invalid-citation streams are discarded instead of saved as completed answers.

See [December 7 validation](docs/STREAMING_VALIDATION_2026-12-07.md). Run `python scripts/check_streaming.py --output /path/to/report.json` for real-model validation. It records stream events and the sent prompt, and matches each evidence block to the index. This is separate from fixture-based unit/UI tests.

## Native startup

Use Python 3.12, install a suitable PyTorch wheel, then:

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

PowerShell environment syntax is `$env:RAG_INDEX_ROOT='C:\absolute\path\data\vectordb'`; use the same variable names for the other paths. The CLI and frontend set their own import paths and can be launched from another working directory. The frontend exposes an unchecked abstract-semantic-search checkbox.

The LLM server must supply `/tokenize`, `/apply-template`, and `/v1/chat/completions`, as llama.cpp does. A generic OpenAI-compatible chat endpoint alone is insufficient. Configure Qwen reasoning off, context 8192 and the model alias above. `check_service.py` performs health/tokenization/template checks without generating an answer. Existing Windows multi-model serving utilities are preserved in [exploration/local-llm](../exploration/local-llm/README.md); the deployment runtime does not import them.

## Container configuration

```bash
cd deployment
cp configs/env.example .env
# Set the absolute RAG_DATA_HOST_PATH and your LLM endpoint in .env.
docker compose config --quiet
docker compose up --build -d
```

Only this directory is the build context. Indexes and metadata are mounted read-only at `/data`; model downloads use a persistent `/cache` volume. The application binds to host loopback port 8501. Place it behind the cloud ingress/authentication layer when publishing it. The Qwen server is external, not started by Compose. In a Linux cloud deployment, a host llama.cpp server bound only to `127.0.0.1` is not reachable via the container host gateway: use an appropriately reachable private endpoint or the same private container network. Do not expose an unauthenticated inference port publicly.

Container health checks only the web process, not corpus or model readiness. Run both preflight scripts in the runtime environment before serving queries. The container build was not executed during this reorganization because the local Docker daemon was not running; see [validation](docs/VALIDATION.md).

## Checks

```bash
# From deployment:
PYTHONPATH=backend python -m unittest discover -s tests -v
```

On PowerShell use `$env:PYTHONPATH=(Resolve-Path backend).Path` before the unittest command. Tests use fixtures, no benchmark generation. See [architecture](docs/ARCHITECTURE.en.md), [assets](docs/ASSETS.md), and [validation](docs/VALIDATION.md).

## Manual fallback: Traditional 48→24

The [Traditional 48→24 CLI](fallbacks/traditional_48_rag.py) uses hybrid retrieval for up to 48 chunks, cross-encoder reranking for up to 24 chunks, and one Qwen generation with a 4,096-token evidence budget. Run it manually from the repository root with the exploration environment, matching indexes, and a configured Qwen endpoint.

```bash
python deployment/fallbacks/traditional_48_rag.py "QUESTION" --dataset data-v2 --index-root PATH
```
