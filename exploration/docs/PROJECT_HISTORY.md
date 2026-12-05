[English](PROJECT_HISTORY.md) | [简体中文](PROJECT_HISTORY.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# ResearchPilot — Adaptive Agentic RAG over AI Research Papers

CS 6120 NLP final project (Yen-Wei Lin, Chen-Yen Wu, Zhenyu Wang).
This repo contains the **data + vector DB** pipeline, a fixed two-stage RAG demo, and the new **Traditional Hybrid / Adaptive V2** implementation on this branch. [Current architecture, CLI and optional abstract-dense switch](RAG_V2_DESIGN.en.md) ([中文](RAG_V2_DESIGN.zh-CN.md)). Full-text dense and title/abstract BM25 are mandatory; abstract dense defaults off. The previous modes remain available for comparisons. This branch is not a production deployment or a completed quality benchmark.

Details, numbers and the reasoning behind every data decision are in **[DATA.md](DATA.md)**.

Latest RAG comparison: [36 paired questions, before/after answer quality and response time](../experiments/rag-v2-36-paired-2026-12-05/README.en.md). Stopped early at the user's request; summarizes 72 new answers; detailed responses and reviews remain local. This is not a completed 50-question benchmark.

Local GPU model serving is available in **[deployment/local-llm](../local-llm/README.md)**, including reproducible installation, Qwen/Llama/DeepSeek switching, an English API client, and the [complete deployment log](../local-llm/DEPLOYMENT_LOG_2026-12-04.md). Model weights, credentials, and raw runtime logs are excluded from Git. The fixed Qwen RAG demo and clickable evidence citations passed [basic live acceptance on the RTX 3080](RAG_ACCEPTANCE_2026-12-04.md); formal answer-quality evaluation remains pending.

## Status

| Part | Status |
|---|---|
| **Hierarchical full-text corpus: 10,679 most-cited AI papers, abstract + full text for every paper** | ✅ done: full-text vectors (`papers_fulltext`), abstract vectors (`papers_abstracts`), raw dataset (`papers.jsonl.gz`) |
| Paper metadata on every chunk (title, authors, publication date, venue, tags, citations, Anthology link) + date / citation filters | ✅ done |
| ACL Anthology metadata + abstracts (136,547 papers, abstract-only, broad search) | ✅ done |
| QASPER + LitSearch downloaded | ✅ done |
| Chunking strategy chosen by experiment | ✅ done (`section-192-hdremb`) |
| On-demand full text for any Anthology paper (arXiv LaTeX) | ✅ done (`researchpilot/fulltext.py`) |
| Router training labels from QASPER | ✅ done (`data/processed/router_labels.csv`) |
| Dense retrieval baseline on LitSearch | ✅ R@5 0.507 / R@20 0.665 / nDCG@10 0.449 |
| Fixed two-stage retrieval + local Qwen generator + clickable evidence UI | ✅ basic live acceptance; [results and limits](RAG_ACCEPTANCE_2026-12-04.md) |
| Traditional hybrid recall and bounded Adaptive V2, optional abstract dense | Implemented on this branch; [architecture and limits](RAG_V2_DESIGN.en.md), [acceptance](RAG_V2_ACCEPTANCE_2026-12-05.en.md) |
| Router training, held-out quality evaluation, production deployment | Pending ([Handoff](#handoff-whats-next)); historical roadmap below must not be read as V2 acceptance |

## Setup

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu128   # or the CPU build
pip install -r requirements.txt
```

The corrected application corpus is tracked with Git LFS under
[`data/releases/data-v2-titlefix-1606-09375-v1`](../../data/releases/data-v2-titlefix-1606-09375-v1).
Extract it using [Select the data-v2 corpus](#select-the-data-v2-corpus) below.
Unpacked runtime indexes remain outside Git. The legacy evaluation assets are available separately:

```bash
mkdir -p data/processed data/vectordb
git lfs install
git lfs pull --include="data/releases/data-v2-titlefix-1606-09375-v1/**"
# data-v1: Anthology abstracts + QASPER/LitSearch eval indexes (~670 MB)
gh release download data-v1 -R linuslin0516/ResearchPilot -D data
tar -xzf data/vectordb.tar.gz -C data && rm data/vectordb.tar.gz
gunzip -c data/anthology_papers.jsonl.gz > data/processed/anthology_papers.jsonl && rm data/anthology_papers.jsonl.gz
```

RAM: `papers_fulltext` needs ~1.4 GB (vectors stored as float16), everything together ~3 GB.

Raw data (QASPER JSON, LitSearch, arXiv sources) is only needed for evaluation or rebuilding: `python scripts/02_download_benchmarks.py`. Full rebuild order: `01` → `02` → `04 --only anthology_abstracts,litsearch_corpus,qasper_fulltext` → `10 candidates` / `10 fetch` → `12 citations` / `12 convert` → `04 --only papers_abstracts,papers_fulltext` → `13 --patch` → `14` → `09`.

## Using the vector DB

### Hierarchical retrieval (main corpus)

```python
from researchpilot.hierarchical import HierarchicalIndex
hx = HierarchicalIndex()
hx.search_papers("hallucination in abstractive summarization", n=5)      # level 1: which papers
hx.search("Which methods reduce hallucination in summarization?", n_papers=5, k=8)   # level 2: passages inside them

# filter by publication date / citation count / venue, and optionally sort the top n by citations or date
hx.search_papers("retrieval-augmented generation", n=10, min_year=2020, min_citations=100, sort_by="cited_by_count")
hx.search("How is dependency parsing evaluated?", n_papers=5, k=8, venues=["ACL", "EMNLP"], max_year=2015)
```

Every result row (papers and chunks) carries the paper's `title`, `authors`, `publication_date`, `year`, `venue_short`, `tags`, `cited_by_count` and `anthology_url`, so the generator can cite "Author et al. (year)" and the UI can link the paper.

Shell: `python -m researchpilot.hierarchical "your question"`.

### Any single index

Every index is `data/vectordb/<name>/{index.faiss, meta.parquet, config.json}`; row *i* of `meta.parquet` is vector *i*.

```python
import json, faiss, pandas as pd
from sentence_transformers import SentenceTransformer

d = "data/vectordb/papers_abstracts"
cfg = json.load(open(f"{d}/config.json"))
index, meta = faiss.read_index(f"{d}/index.faiss"), pd.read_parquet(f"{d}/meta.parquet")
model = SentenceTransformer(cfg["model"])                     # BAAI/bge-base-en-v1.5
q = model.encode([cfg["query_prefix"] + "contrastive image-text pretraining"],
                 normalize_embeddings=True)                   # the query prefix is REQUIRED for BGE
scores, ids = index.search(q, 20)
print(meta.iloc[ids[0]][["paper_id", "title", "year", "cited_by_count"]])
```

| Index | Vectors | Unit | Used for |
|---|---|---|---|
| **`papers_abstracts`** | 10,679 | title + abstract, one per paper | **App, level 1** |
| **`papers_fulltext`** | 739,151 | section-192 chunks of the same 10,679 papers (fp16) | **App, level 2** |
| `anthology_abstracts` | 136,547 | title + abstract (title only for 38% old papers) | broad Anthology search (no full text for most) |
| `arxiv_fulltext` | 13,232+ (grows on demand) | chunks | on-demand full text for Anthology papers |
| `qasper_fulltext` | 77,494 | chunks, `split` column = train/dev/test | QASPER eval |
| `litsearch_corpus` | 64,183 | title + abstract | LitSearch eval |

`papers_*` join on `paper_id`: an arXiv ID (e.g. `1706.03762`) or `s2:<corpusid>` for LitSearch papers.

**The three parts of the corpus** (same 10,679 papers, same `paper_id`):

| Part | Where | What |
|---|---|---|
| Full-text embeddings | `data/vectordb/papers_fulltext` | 739,151 chunk vectors; `meta.parquet` = chunk text + section + all paper metadata |
| Abstract embeddings | `data/vectordb/papers_abstracts` | 10,679 vectors (title + abstract); `meta.parquet` = paper metadata + abstract |
| Raw dataset | `data/processed/papers.jsonl.gz` (128 MB) | one JSON per paper: metadata, abstract, `full_text` sections/paragraphs, figure & table captions |

Paper metadata: `title`, `authors` (99.9%), `publication_date` (99.9%, `YYYY-MM-DD`, or the year alone if no exact date is known), `year`, `venue`, `venue_short` (ACL / EMNLP / ICLR / NeurIPS …), `field` + `tags`, `cited_by_count` (+ `citation_source`: OpenAlex or Semantic Scholar), `anthology_id` / `anthology_url` (7,707 papers).

## Decisions that affect your part

1. **The data-v2 corpus covers 10,679 papers** with abstract and full-text indexes joined by `paper_id`. See DATA.md §6.
2. **Chunks use `section-192-hdremb`.** Consecutive paragraphs stay within a section, figure and table captions are separate chunks, and long paragraphs are windowed. The QASPER study recorded 0.63 gold-evidence coverage versus 0.41 for fixed windows at the same context budget.
3. Keep the evidence body equal to `meta.text`. Titles, sections and per-answer citation IDs can be formatted separately and count toward the prompt budget. Preserve the stable `chunk_id` for provenance.
4. The legacy ACL Anthology cache has partial arXiv coverage. Avoid bulk arXiv downloads. The data-v2 corpus already provides full text for its scoped papers.
5. **Evaluate official LitSearch on `litsearch_corpus`.** The data-v2 application corpus includes 9,638 papers from LitSearch S2ORC, and the official benchmark uses Semantic Scholar IDs.
6. Dense retrieval remains the existing within-paper baseline. Compare hybrid recall and reranking on the fixed corpus under a shared evaluation setup.
7. QASPER multi-paragraph share is **35%** under the recorded labeling rule. Check the source and definition before citing it.

## Handoff: what's next

Pick an item, put your name on it, open a branch / PR.

| # | Task | Inputs ready | Notes |
|---|---|---|---|
| 1 | **Hybrid retrieval**: BM25 + dense, RRF fusion, cross-encoder reranker (e.g. `BAAI/bge-reranker-base`) | all indexes; `scripts/08_eval_litsearch.py` as eval template | Report R@5/R@20/nDCG@10 on LitSearch vs the dense baseline above. Also break down by publication year (proposal) |
| 2 | **Generator**: 7–8B instruct model (Qwen / Llama) on vLLM, NEU Explorer HPC | chunk `text` + `chunk_id` for citations | Prompt must force a citation per claim and allow "unanswerable" |
| 3 | **Router**: TF-IDF + logistic regression vs a prompted LLM | `data/processed/router_labels.csv` (train/dev/test) | Very imbalanced (`direct` 2.8%): class weights, per-class F1. `needs_fulltext` → level 1 vs level 2 |
| 4 | **Multi-hop loop**: decompose → retrieve per sub-question → check coverage → re-query (max 3 rounds) | `HierarchicalIndex` | Log LLM calls + latency per query (proposal metric) |
| 5 | **Evaluation harness**: the 4 systems (LLM only / BM25 RAG / hybrid+rerank / hybrid+router) | QASPER official evaluator in `data/raw/qasper/` (from the test tarball); LitSearch script | Answer F1, evidence F1, unanswerable detection, citation precision (LLM judge + 100 hand-checked) |
| 6 | **App**: FastAPI + web UI with clickable citations, Cloud Run (min instances 0) | `HierarchicalIndex` | ~3 GB RAM for indexes: size the Cloud Run instance, or serve retrieval from HPC. Budget alerts at $10/$25/$40 |
| 7 | **Report items from the data part** | DATA.md, `data/processed/*` | Hand-audit 50 converted papers (LaTeX and S2ORC); update chunking paragraph; describe corpus selection (§6) |

## Repo layout

```
scripts/01_parse_anthology.py        Anthology BibTeX -> data/processed/anthology_papers.jsonl
scripts/02_download_benchmarks.py    QASPER v0.3, LitSearch
scripts/03_chunking_experiment.py    chunkers + the chunking study (also imported as a library)
scripts/04_build_vectordb.py         builds all FAISS indexes
scripts/05_query.py                  CLI smoke test for any index
scripts/06_fetch_arxiv_source.py     Anthology -> arXiv ID -> LaTeX source (pilot)
scripts/07_latex_to_json.py          LaTeX -> QASPER-style JSON (sections, paragraphs, captions)
scripts/08_eval_litsearch.py         dense baseline on LitSearch
scripts/09_router_labels.py          router labels from QASPER
scripts/10_build_ai_corpus.py        top-cited AI papers (OpenAlex) -> arXiv LaTeX full text
scripts/11_finalize_after_fetch.py   waits for 10, then builds the papers_* indexes
scripts/12_litsearch_fulltext.py     top-cited LitSearch papers (S2 citations) -> cleaned S2ORC full text
scripts/13_enrich_metadata.py        Anthology IDs, authors, dates, venues, tags -> copied onto every chunk
scripts/14_export_papers.py          raw dataset export -> data/processed/papers.jsonl.gz
researchpilot/hierarchical.py        two-level retrieval over papers_abstracts -> papers_fulltext
researchpilot/fulltext.py            on-demand full text for Anthology papers
data/processed/*.json|csv            experiment results, labels, citation counts (small files are committed)
```

### Fixed two-stage RAG demo

[中文架构与验收说明](RAG_ARCHITECTURE.zh-CN.md) · [English architecture and validation guide](RAG_ARCHITECTURE.en.md)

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

The interface now defaults to **Traditional RAG** (body dense + title/abstract
BM25) and also offers **Adaptive V2** with bounded evidence/answer checks.
**Include abstract semantic search** defaults unchecked. Legacy abstract-first
modes remain explicitly labeled. Use `RAG_INDEX_ROOT`, `RAG_K1`, `RAG_K2`, and
optionally `RAG_FULLTEXT_DIRECTORY` to select the corpus and body index.
`RAG_ABSTRACT_THRESHOLD` applies to the legacy adaptive modes. See the
[current architecture](RAG_V2_DESIGN.en.md) for limits and evaluation caveats.

### Select the data-v2 corpus

On the `Michael` branch, only the **title-corrected** database archives are tracked
under [data/releases/data-v2-titlefix-1606-09375-v1](../../data/releases/data-v2-titlefix-1606-09375-v1) using Git LFS.
This directory contains corrected abstracts, fulltext-192, fulltext-384 and the corrected raw corpus, plus checksums and reports.
Historical originals remain in Git history and the original GitHub Releases. Install
[Git LFS](https://git-lfs.com/) before checking out the data, then run from the
repository root:

```bash
git lfs install
git lfs pull --include="data/releases/data-v2-titlefix-1606-09375-v1/**"
cd data/releases/data-v2-titlefix-1606-09375-v1
sha256sum -c SHA256SUMS.txt
cd ../../..
# Use a fresh directory; the app expects these two index folder names.
mkdir -p data/vectordb/titlefix192
tar -xzf data/releases/data-v2-titlefix-1606-09375-v1/papers_abstracts_titlefix_v1.tar.gz -C data/vectordb/titlefix192
tar -xzf data/releases/data-v2-titlefix-1606-09375-v1/papers_fulltext_192_titlefix_v1.tar.gz -C data/vectordb/titlefix192
mv data/vectordb/titlefix192/papers_abstracts_titlefix_v1 data/vectordb/titlefix192/papers_abstracts
mv data/vectordb/titlefix192/papers_fulltext_192_titlefix_v1 data/vectordb/titlefix192/papers_fulltext
```

These archives match the [corrected Release](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2-titlefix-1606-09375-v1).
To use 384, repeat the extraction in a separate fresh root with the corrected 384 archive,
renaming its extracted folder to `papers_fulltext` and pairing it with the same corrected abstracts.
See [the repair/version guide](EMBEDDING_TITLEFIX_1606_09375.md). Downloading archives does not switch a running app.

Traditional, Adaptive V2 and the legacy modes support the **data-v2 192 or 384**
corpus. Extract `papers_abstracts` and `papers_fulltext` as shown above. In the
app select **data-v2** and set the index root to `data/vectordb/titlefix192`, or use:

```text
python scripts/traditional_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
python scripts/adaptive_v2_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
python scripts/adaptive_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
python scripts/adaptive_hybrid_rag.py "How does CLIP classify images zero-shot?" --dataset data-v2 --index-root data/vectordb/titlefix192
```

`RAG_DATASET=data-v2` sets the selection for the paper-retrieval modes. The
legacy default remains `data-v1`, and the original baseline uses its own v1
indexes. With data-v2, passages and abstracts are matched by `paper_id`. The
app displays the exact evidence text and uses ACL Anthology, arXiv, or Semantic
Scholar identifiers for paper links. Where available, it also displays authors
and publication date. Select the separate 384 index through `--fulltext-directory`
or `RAG_FULLTEXT_DIRECTORY`; do not overwrite 192 or mix corrected/original snapshots.

### Run RAG workflows from the command line

Start the same local Qwen server used by the web app, then run from the repository root:

```text
python scripts/traditional_rag.py "What limitations of ROUGE are discussed?"
python scripts/adaptive_v2_rag.py "What limitations of ROUGE are discussed?"
python scripts/adaptive_v2_rag.py "What limitations of ROUGE are discussed?" --abstract-dense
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
