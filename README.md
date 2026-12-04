# ResearchPilot — Adaptive Agentic RAG over the ACL Anthology

CS 6120 NLP final project (Yen-Wei Lin, Chen-Yen Wu, Zhenyu Wang).
This repo contains the **data + vector DB** pipeline and a locally verified **fixed two-stage RAG demo**. The remaining agentic system work is listed under [Handoff](#handoff-whats-next).

Details, numbers and the reasoning behind every data decision are in **[DATA.md](DATA.md)**.

Local GPU model serving is available in **[deployment/local-llm](deployment/local-llm/README.md)**, including reproducible installation, Qwen/Llama/DeepSeek switching, an English API client, and the [complete deployment log](deployment/local-llm/DEPLOYMENT_LOG_2026-12-04.md). Model weights, credentials, and raw runtime logs are excluded from Git. The fixed Qwen RAG demo and clickable evidence citations passed [basic live acceptance on the RTX 3080](docs/RAG_ACCEPTANCE_2026-12-04.md); formal answer-quality evaluation remains pending.

## Status

| Part | Status |
|---|---|
| ACL Anthology metadata + abstracts (136,547 papers) | ✅ done |
| QASPER + LitSearch downloaded | ✅ done |
| Chunking strategy chosen by experiment | ✅ done (`section-192-hdremb`) |
| Vector DB: 4 FAISS indexes | ✅ done |
| On-demand full text (arXiv LaTeX → chunks → index) | ✅ done (`researchpilot/fulltext.py`) |
| Router training labels from QASPER | ✅ done (`data/processed/router_labels.csv`) |
| Dense retrieval baseline on LitSearch | ✅ R@5 0.507 / R@20 0.665 / nDCG@10 0.449 |
| Fixed two-stage retrieval + local Qwen generator + clickable evidence UI | ✅ basic live acceptance; [results and limits](docs/RAG_ACCEPTANCE_2026-12-04.md) |
| Hybrid retrieval + reranker, router model, agent loop, eval harness, production app | ⏳ next ([Handoff](#handoff-whats-next)) |

## Setup

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu128   # or the CPU build
pip install -r requirements.txt
```

`data/` (~6 GB) is **not in git**. The prebuilt vector DB is attached to the [`data-v1` release](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v1). **Use this** (~670 MB download):

```bash
mkdir -p data/processed
gh release download data-v1 -R linuslin0516/ResearchPilot -D data
tar -xzf data/vectordb.tar.gz -C data && rm data/vectordb.tar.gz
gunzip -c data/anthology_papers.jsonl.gz > data/processed/anthology_papers.jsonl && rm data/anthology_papers.jsonl.gz
```

You only need the raw data (QASPER JSON, LitSearch, arXiv sources) for evaluation or for rebuilding. Get it with `02_download_benchmarks.py`. To rebuild everything from scratch:

```bash
mkdir -p data/raw data/processed
curl -L -o data/raw/anthology+abstracts.bib.gz https://aclanthology.org/anthology+abstracts.bib.gz   # 47 MB
python scripts/01_parse_anthology.py
python scripts/02_download_benchmarks.py      # QASPER + LitSearch
python scripts/04_build_vectordb.py --only anthology_abstracts,litsearch_corpus,qasper_fulltext   # ~15 min on a 16 GB GPU
python scripts/06_fetch_arxiv_source.py -n 1000   # optional pilot (~15 min, arXiv rate limit)
python scripts/07_latex_to_json.py
python scripts/04_build_vectordb.py --only arxiv_fulltext
python scripts/09_router_labels.py
```

## Using the vector DB

Every index is `data/vectordb/<name>/{index.faiss, meta.parquet, config.json}`; row *i* of `meta.parquet` is vector *i*.

```python
import json, faiss, pandas as pd
from sentence_transformers import SentenceTransformer

d = "data/vectordb/anthology_abstracts"
cfg = json.load(open(f"{d}/config.json"))
index, meta = faiss.read_index(f"{d}/index.faiss"), pd.read_parquet(f"{d}/meta.parquet")
model = SentenceTransformer(cfg["model"])                     # BAAI/bge-base-en-v1.5
q = model.encode([cfg["query_prefix"] + "faithfulness metrics for long-document summarization"],
                 normalize_embeddings=True)                   # the query prefix is REQUIRED for BGE
scores, ids = index.search(q, 20)
print(meta.iloc[ids[0]][["anthology_id", "title", "year"]])
```

| Index | Vectors | Unit | Used for |
|---|---|---|---|
| `anthology_abstracts` | 136,547 | title + abstract (title only for 38% old papers) | App, level 1 |
| `arxiv_fulltext` | 13,232+ (grows on demand) | chunks | App, level 2 (full text) |
| `qasper_fulltext` | 77,494 | chunks, `split` column = train/dev/test | QASPER eval |
| `litsearch_corpus` | 64,183 | title + abstract | LitSearch eval |

Full text for one paper, fetched only when needed:

```python
from researchpilot.fulltext import FullTextStore
store = FullTextStore()
if store.ensure("2020.acl-main.703") == "ok":
    hits = store.search("Which pre-training objectives are compared?", anthology_ids=["2020.acl-main.703"], k=5)
```

Quick test from the shell: `python scripts/05_query.py anthology_abstracts "your question"`.

## Decisions that affect your part

1. **Chunks are `section-192-hdremb`, not "~300 tokens with overlap" as the proposal says.** Consecutive paragraphs of one section are packed up to 192 tokens, figure/table captions are separate chunks, and there is no overlap. On QASPER it covers 0.63 of the gold evidence vs 0.41 for 300-ish-token fixed windows (same context budget). **Update the report text.**
2. Keep evidence body text equal to `meta.text`. The fixed demo wraps it with an evidence ID, title and section for source identification; these wrappers also count toward its token budget. The UI displays the original body separately from the title and section. Stable `chunk_id` provenance is a follow-up beyond the demo's per-answer IDs.
3. **Only ~26% of Anthology papers have arXiv LaTeX.** For the rest, the agent answers from the abstract. This is a reportable number (proposal promised it).
4. **LitSearch must be evaluated on `litsearch_corpus`**, not on the Anthology index (its gold IDs are Semantic Scholar corpus IDs).
5. Inside a single paper, BM25 / hybrid did **not** beat dense retrieval. Hybrid is still worth testing across papers (LitSearch).
6. QASPER multi-paragraph share is **35%** by our count, not the 55.5% in the proposal. Check it before citing.

## Handoff: what's next

Pick an item, put your name on it, open a branch / PR.

| # | Task | Inputs ready | Notes |
|---|---|---|---|
| 1 | **Hybrid retrieval**: BM25 + dense, RRF fusion, cross-encoder reranker (e.g. `BAAI/bge-reranker-base`) | all indexes; `scripts/08_eval_litsearch.py` as eval template | Report R@5/R@20/nDCG@10 on LitSearch vs the dense baseline above. Also break down by publication year (proposal) |
| 2 | **Generator**: 7–8B instruct model (Qwen / Llama) on vLLM, NEU Explorer HPC | chunk `text` + `chunk_id` for citations | Prompt must force a citation per claim and allow "unanswerable" |
| 3 | **Router**: TF-IDF + logistic regression vs a prompted LLM | `data/processed/router_labels.csv` (train/dev/test) | Very imbalanced (`direct` 2.8%): class weights, per-class F1. Use `needs_fulltext` to decide abstract vs full text |
| 4 | **Multi-hop loop**: decompose → retrieve per sub-question → check coverage → re-query (max 3 rounds) | `FullTextStore`, indexes | Log LLM calls + latency per query (proposal metric) |
| 5 | **Evaluation harness**: the 4 systems (LLM only / BM25 RAG / hybrid+rerank / hybrid+router) | QASPER official evaluator in `data/raw/qasper/` (from the test tarball); LitSearch script | Answer F1, evidence F1, unanswerable detection, citation precision (LLM judge + 100 hand-checked) |
| 6 | **App**: FastAPI + web UI with clickable citations, Cloud Run (min instances 0) | `FullTextStore`, indexes | Budget alerts at $10/$25/$40; keep the LLM on HPC |
| 7 | **Report items from the data part** | `data/processed/arxiv_conversion_report.csv` | Hand-audit 50 converted papers; update chunking paragraph; cite numbers from DATA.md |

## Repo layout

```
scripts/01_parse_anthology.py        Anthology BibTeX -> data/processed/anthology_papers.jsonl
scripts/02_download_benchmarks.py    QASPER v0.3, LitSearch
scripts/03_chunking_experiment.py    chunkers + the chunking study (also imported as a library)
scripts/04_build_vectordb.py         builds the 4 FAISS indexes
scripts/05_query.py                  CLI smoke test for any index
scripts/06_fetch_arxiv_source.py     Anthology -> arXiv ID -> LaTeX source (pilot)
scripts/07_latex_to_json.py          LaTeX -> QASPER-style JSON (sections, paragraphs, captions)
scripts/08_eval_litsearch.py         dense baseline on LitSearch
scripts/09_router_labels.py          router labels from QASPER
researchpilot/fulltext.py            on-demand full text store (used by the app / agent)
data/processed/*.json|csv            experiment results + labels (small files are committed)
```

### Fixed two-stage RAG demo

[中文架构与验收说明](docs/RAG_ARCHITECTURE.zh-CN.md) · [English architecture and validation guide](docs/RAG_ARCHITECTURE.en.md)

Restore the `data-v1` indexes above, install the repository requirements and
`streamlit`, then start the Qwen profile using the local model serving guide.
Run from the repository root:

```text
python -m streamlit run rag_app.py --server.address 127.0.0.1
```

The demo defaults to the same machine's Qwen service. Set `LLM_BASE_URL`,
`LLM_MODEL` and, if needed, `LLM_API_KEY` in the process environment.
Pick abstract-only or cached-full-text mode, optionally enter an ACL Anthology
ID, and click an answer citation to view the exact evidence supplied to Qwen.
The full-text mode reads the existing index without downloading more papers.

The same interface also offers **Traditional RAG** (full-text-only paper recall)
and **Adaptive RAG** (abstract-first recall with full-text backfill). Both rerank
papers with `BAAI/bge-reranker-base`, then select cited evidence from the retained
papers. Use `RAG_INDEX_ROOT` to point both modes at the comparison corpus and
`RAG_K1`, `RAG_K2`, and `RAG_ABSTRACT_THRESHOLD` to configure the run. See the
architecture guides above for defaults and the evaluation protocol.

### Run RAG workflows from the command line

Start the same local Qwen server used by the web app, then run from the repository root:

```text
python scripts/traditional_rag.py "What limitations of ROUGE are discussed?"
python scripts/traditional_rag.py "What limitations of ROUGE are discussed?" --baseline
python scripts/adaptive_rag.py "What limitations of ROUGE are discussed?"
python scripts/adaptive_hybrid_rag.py "What limitations of ROUGE are discussed?"
```

All commands return JSON with the answer, cited passages, source URLs,
evidence token count, and retrieval details. Use `--baseline abstract` for the
abstract-only variant of the fixed baseline. These scripts accept `--paper-id`,
`--compare`, and `--index-root`. The reranking workflows also accept `--k1`
and `--k2`; both adaptive scripts accept `--abstract-threshold`.

Adaptive Hybrid RAG combines BM25 and BGE abstract rankings with reciprocal rank
fusion before the same full-text backfill and reranking stages.
