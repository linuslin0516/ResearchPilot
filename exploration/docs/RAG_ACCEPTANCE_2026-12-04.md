[English](RAG_ACCEPTANCE_2026-12-04.md) | [简体中文](RAG_ACCEPTANCE_2026-12-04.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# Local RAG acceptance — December 4, 2026

**Result: basic live integration passed on the RTX 3080 host.** Real BGE retrieval, the released FAISS indexes, local Qwen generation, and clickable evidence were exercised together. This is a functional acceptance record, not a formal answer-quality benchmark.

## Code and data provenance

- Runtime code tested: `685ae809ee0eb8a9f23f82705a081058916190ed` on `Michael`, including `rag_app.py`, `researchpilot/rag.py`, and the shared CPU embedder path in `fulltext.py`.
- Work ran in a separate `ResearchPilot-rag-check` worktree on `codex/rag-acceptance`. The original `ResearchPilot` checkout and its uncommitted experiment files were preserved. Teammate documentation commit `6bb12af` was fast-forwarded before adding this report; it did not change runtime code.
- Private repository release: [data-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v1), asset `vectordb.tar.gz`, 625,730,953 bytes, SHA256 `0989fc59631f6a26ddae68681c9916b5397f82513fc90937a8d13ed17e757d68`.
- Only `anthology_abstracts` and `arxiv_fulltext` were extracted. Actual index/metadata counts: **136,547 abstract vectors** and **13,232 full-text chunks**, both 768 dimensions. No new index build, online paper fetch, QASPER/LitSearch extraction, or GCP resource was used.
- Embedding: cached `BAAI/bge-base-en-v1.5`, revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`, CPU, normalized vectors, the release's query prefix and 512-token encoder limit. Full-text search uses scoped vectors from the released FAISS store.
- Generation: `researchpilot-qwen3-8b`, Qwen3-8B Q4_K_M, llama.cpp b12977, CUDA. RTX 3080 10,240 MiB, NVIDIA driver 610.47. Server log confirms **37/37 layers offloaded**, CUDA model buffer 4,455.34 MiB, context 8,192 and one slot. Whole-card memory at the final idle check was 7,744 MiB; that includes other GPU users and is not model-only memory.
- Generation limits: evidence 2,048 Qwen tokens including labels/title/section; answer maximum 1,024; temperature 0.2; thinking disabled by the server profile; 128-token safety margin when checking the rendered prompt.

## Reproduce on the current Windows host

The app uses the existing Python 3.12 environment in the adjacent original checkout. From `ResearchPilot-rag-check` in PowerShell:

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

If port 8501 already serves the current app, use it instead of launching another process. Neither app nor model auto-starts after a machine reboot. On a fresh checkout, follow the [model installation guide](../local-llm/README.md), restore the two indexes under `data/vectordb`, and install the repository requirements plus Streamlit. Offline mode requires the BGE cache already present; otherwise obtain that model first. Do not copy host-specific cache paths onto another machine.

For this acceptance, missing packages were installed into the existing environment: `faiss-cpu==1.16.0`, `pandas==3.0.6`, `pyarrow==26.0.1`, `pylatexenc==2.11`, `requests==2.31.0`, and `streamlit==1.68.0`. Existing packages included `sentence-transformers==6.3.0`, `transformers==5.26.0`, `torch==2.11.0+cu128`, `numpy==2.5.3`, and `rank-bm25==0.2.2`. This records observed versions, not a cross-platform dependency lock.

Open **http://127.0.0.1:8501/** in the 3080 host's browser. The model API is **http://127.0.0.1:8000/v1**. Both listeners were checked as `127.0.0.1`, so these addresses do not provide access from the Mac or LAN. No firewall/public access change was made.

## Four real questions

The first API run produced the following results. Times include retrieval, tokenization/template calls, generation and evidence validation after loading the retriever; they exclude initial BGE/index loading. Single-run timings are not a throughput benchmark.

| Case and UI settings | Question | Observed result | Candidates / body | Evidence tokens | Total time |
| --- | --- | --- | --- | --- | --- |
| Abstracts only; ID empty | What approaches are used to evaluate factual consistency in abstractive summarization? | Cited real abstracts, including FactCC (`2020.emnlp-main.750`). Broad answer also blended evaluation methods with factuality-improvement methods; relevance needs refinement. | 20 / 0 | 2,012 | 5.657 s |
| Cached full text; ID `L16-1130` | Why can ROUGE be misleading when evaluating summaries of scientific articles, and what alternatives does this paper discuss? | Explained lexical-overlap/paraphrasing limits and SERA; cited Results and Discussion, Introduction and Conclusions from the requested paper. | 24 / 24 | 2,007 | 2.682 s |
| Cached full text; ID `L16-1130` | What exact RTX 5090 GPU memory consumption and electricity cost in US dollars were reported for the experiments? | Exactly: `The available evidence is insufficient to answer this question.` No citations. This response came from the live model despite retrieved evidence. | 24 / 24 | 1,981 | 1.266 s |
| Cached full text; ID empty | What limitations of ROUGE are discussed in Revisiting Summarization Evaluation for Scientific Articles? | Automatic paper retrieval followed by scoped body retrieval found `L16-1130`; answered using its full-text chunks. | 27 / 24 | 2,036 | 3.780 s |

## Evidence and browser checks

The real API harness recorded actual request messages and responses, retrieved candidates, timings, and SHA256 values for cited text. Every displayed source's paper ID and exact text matched the corresponding index metadata; every cited source was present in the live generation input. No handmade evidence or simulated API was used.

All four questions were also submitted through the Streamlit form. Actual browser clicks established:

- Abstract answer `[E3]` navigated to `#source-E3`, heading `[E3] Evaluating the Factual Consistency of Abstractive Text Summarization`, with the matching FactCC abstract. The heading was at approximately 60 CSS pixels from the viewport top.
- Explicit-paper answer `[E5]` navigated to `#source-E5`, the Conclusions evidence for *Revisiting Summarization Evaluation for Scientific Articles*. The matching evidence was visible; its paper links were ACL `L16-1130` and arXiv `1604.00400`.
- The insufficient-evidence submission replaced the previous answer with the refusal and removed all previous source blocks.
- Automatic two-stage answer `[E11]` navigated to `#source-E11`, the same paper's **Results and Discussion ::: Rouge** evidence, approximately 60 CSS pixels from the viewport top. The displayed passage explains scientific paraphrasing and terminology variation, and why term matching can be inaccurate.

Internal citations jump to the exact extracted evidence in the app. External ACL/arXiv buttons link to the paper, not to an exact PDF page or character range. The indexed text is converted LaTeX/plain text and can contain conversion artifacts. Model sampling can change wording and the subset of cited IDs across requests; each answer's ID mapping is local to that answer.

To rerun the automated live assertions, while Qwen is running and the environment above is set:

```powershell
& $python scripts/check_live_rag.py
```

It makes real generation calls, requires citations for the answerable cases, checks ID/title/section/text blocks against the actual prompt, matches source text to index metadata, checks the evidence budget, requires real body evidence for the full-text cases, and asserts the exact refusal for the insufficient-evidence case. Any failed requirement exits with an error. Browser navigation remains a separate manual check. The trace is written after each completed case; require the final `PASS all four live cases` line before treating a run as complete.

The committed script was itself run successfully against the live system:

```text
PASS abstract: 20 candidates, 2012 evidence tokens, 4.993s
PASS paper_fulltext: 24 candidates, 2007 evidence tokens, 2.401s
PASS insufficient: 24 candidates, 1981 evidence tokens, 0.774s
PASS two_stage: 27 candidates, 2036 evidence tokens, 3.465s
PASS all four live cases
```

## Local logs and terminal inspection

Raw traces and logs stay under ignored paths and are not uploaded:

- `data/raw/acceptance/live-rag.json`: initial run, actual model input/output and source hashes.
- `data/raw/acceptance/recheck-live-rag.json`: reusable script's most recent run.
- `data/raw/acceptance/app.stdout.log` and `app.stderr.log`: running page logs.
- Adjacent `llm-runtime/logs/server-qwen-20261204-012521.stderr.log`: active model's original log; inspect `server-process.json` again after switching/restarting.

```powershell
Get-Content data/raw/acceptance/app.stderr.log -Tail 30 -Wait
# In another terminal:
$modelInfo = Get-Content ../llm-runtime/server-process.json -Raw | ConvertFrom-Json
Get-Content -LiteralPath $modelInfo.stderr -Tail 30 -Wait
```

Ctrl+C ends log viewing only. Health checks returned `{"status":"ok"}` for the model and `ok` for `http://127.0.0.1:8501/_stcore/health`. An offline Hugging Face warning was expected because the cached BGE model was used successfully.

## Remaining limitations

- Basic integration passed; answer F1, evidence F1, citation precision and robust unanswerability evaluation are still pending. Correct citation identity does not establish that every claim is supported.
- The runtime rejects unknown citation IDs but does not yet reject every substantive answer with no citations, nor automatically validate claim entailment. The live acceptance script catches missing citations in its three answerable cases only.
- Abstract-only retrieval can produce overly broad answers. The first question exposed this: relevant factuality literature included both evaluation and improvement methods.
- Body coverage is limited to the existing 13,232 chunks. No router, multi-hop loop, reranker, new online full-text ingestion or cloud deployment was added. The multi-paper option and other models were not evaluated in this RAG acceptance.
- Per-answer evidence IDs are not stable chunk identifiers. External-paper deep linking and persistent chunk provenance remain future work.
- The generator currently depends on llama.cpp's `/tokenize` and `/apply-template` in addition to the chat API; another OpenAI-compatible host needs adapter validation.

No blocking runtime defect was observed in these cases, so production RAG code was left unchanged. This follow-up adds repeatable live checks, the acceptance record, and current-status documentation.
