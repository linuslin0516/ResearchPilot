[English](DATA.md) | [简体中文](DATA.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# ResearchPilot — Data & Vector DB

Everything below is reproducible with the scripts in `scripts/` (run from the repo root, in order).
Embedding model for every index: `BAAI/bge-base-en-v1.5` (768-d, normalized, inner product = cosine).
Queries must be prefixed with `Represent this sentence for searching relevant passages: ` (stored in each index's `config.json`).

## 1. Sources

| Source | Script | What we have |
|---|---|---|
| ACL Anthology bulk BibTeX (`anthology+abstracts.bib.gz`) | `01_parse_anthology.py` | 139,624 entries → **136,547 papers** after dropping proceedings volumes / front matter; **85,214 (62.4%) have an abstract** |
| QASPER v0.3 | `02_download_benchmarks.py` | 1,585 papers / **5,049 questions** (train 888/2,593 · dev 281/1,005 · test 416/1,451) |
| LitSearch | `02_download_benchmarks.py` | **597 queries**; corpus_clean = 64,183 papers (S2 corpus IDs, not Anthology IDs) |
| arXiv LaTeX (pilot) | `06_fetch_arxiv_source.py`, `07_latex_to_json.py` | 1,000 sampled Anthology papers (2015+) → 261 have an arXiv ID → **254 converted** |

### Things to know
- **Abstract coverage depends on year**: pre-2015 papers mostly have no abstract in the Anthology (2020–24: 37,086/40,411 have one; <2000: 477/16,288). Title-only papers are still indexed, flagged `has_abstract=False`.
- **arXiv coverage is only 26%** (261/1,000 via Semantic Scholar `externalIds.ArXiv`). So full text from LaTeX is available for roughly 1 in 4 Anthology papers. This is the "share of papers with usable full text" the proposal promised to report. Options: accept it, or add a PDF fallback (e.g. GROBID) for the rest.
- LaTeX → text: 254/261 converted (6 too short, 1 PDF-only). Median 3,910 words and 7.5 captions per paper. Residual LaTeX in 2.6% of paragraphs (was 26.6% before rendering inline math as text). Citations become `<cit.>`, refs `<ref>`, display math `[EQUATION]`. Zero-argument `\newcommand` macros are expanded.
- QASPER: 15% of evidence-bearing questions cite a **table/figure** (`FLOAT SELECTED`), so captions must be their own chunks.
- LitSearch is evaluated against **its own corpus** (`litsearch_corpus` index), not the Anthology index.

## 2. Chunking study (`03_chunking_experiment.py`)

Setup: QASPER questions with gold evidence (dev 879, test 1,278), retrieve inside the question's own paper, fill a fixed LLM context budget with top-ranked chunks, and measure the share of gold-evidence text covered. Comparing at equal **token budget** keeps big chunks from winning just by being big.

Dense retrieval, coverage @1024-token budget:

| Strategy | avg tokens | dev | test |
|---|---|---|---|
| fixed-512 / overlap 128 (≈ proposal's "~300 tok + overlap") | 332 | 0.386 | 0.411 |
| fixed-256 / overlap 64 | 206 | 0.495 | 0.501 |
| paragraph, no header | 94 | 0.605 | 0.615 |
| section-256, header counted in budget | 163 | 0.554 | — |
| section-256 + 1-paragraph overlap | 171 | 0.543 | — |
| **section-192, header in embedding only (chosen)** | 118 | 0.586 | **0.633** |
| section-256, header in embedding only | 143 | 0.592 | 0.608 |
| section-320, no header | 164 | 0.570 | 0.590 |

Full numbers (512/1024/2048 budgets, dense / BM25 / hybrid RRF): `data/processed/chunking_results_*.json`.

**Findings**
1. Structure-aware chunks beat fixed token windows by **+13 to +22 points**.
2. Smaller is better: 100–150 average tokens is the best range, and quality drops at ≥320. Short chunks waste less of the LLM's context on irrelevant text.
3. Overlap does not help once chunks respect paragraph boundaries.
4. A "title | section" header helps the embedding, but it should not be sent to the LLM (it wastes budget).
5. BM25 / hybrid RRF does **not** help inside a single paper; dense alone is best. Hybrid still needs to be tested for cross-paper search (LitSearch).

**Chosen strategy: `section-192-hdremb`.** Pack consecutive paragraphs of one section up to 192 tokens, never crossing sections. Over-long paragraphs are windowed. Every caption is its own chunk. No overlap. Embed `"{title} | {section}\n" + body`, and send only `body` to the LLM. The top three strategies are within 2–3 points of each other (noise range); this one was best on test and its header helps disambiguate across papers.

→ This changes the proposal's "~300-token passages with overlap". We should update the report text.

## 3. Vector DB (`04_build_vectordb.py`)

FAISS `IndexFlatIP` (exact search; fast enough at this size) + `meta.parquet` (row i ↔ vector i) + `config.json`, in `data/vectordb/<name>/`.

| Index | Vectors | Unit | Use |
|---|---|---|---|
| `anthology_abstracts` | 136,547 | title + abstract | App level 1 (router: abstract-only answers) |
| `arxiv_fulltext` | 13,183 | section-192 chunks of 254 pilot papers | App level 2 (full text on demand) |
| `qasper_fulltext` | 77,494 | section-192 chunks, all 1,585 papers (`split` column) | QASPER eval |
| `litsearch_corpus` | 64,183 | title + abstract | LitSearch eval |

Build time on an RTX 5060 Ti (fp16): Anthology 466 s, LitSearch 277 s, QASPER 97 s.

**Dense baseline on LitSearch** (`08_eval_litsearch.py`): Recall@5 **0.507**, Recall@20 **0.665**, nDCG@10 **0.449**
(inline_acl 0.432 / inline_nonacl 0.464 / manual_acl 0.548 / manual_iclr 0.637 R@5). This is the number system (2)–(4) must beat.

Smoke test: `python scripts/05_query.py anthology_abstracts "faithfulness evaluation in long-document summarization"`.

## 4. On-demand full text (`researchpilot/fulltext.py`)

We do not bulk-download all ~35K arXiv sources (about 30 h at arXiv's 3 s/request). Following the proposal, full text is fetched when the agent selects a paper:

```python
from researchpilot.fulltext import FullTextStore
store = FullTextStore()                      # wraps data/vectordb/arxiv_fulltext
store.ensure("2020.acl-main.703")            # 'ok' | 'no_arxiv' | 'no_latex' | 'too_short' | 'network_error:...'
store.search("Which pre-training objectives are compared?", anthology_ids=["2020.acl-main.703"], k=5)
```

- arXiv ID lookup: Semantic Scholar `ACL:<id>`, with a fallback to exact-title search on the arXiv API. The unauthenticated S2 pool is often rate-limited (HTTP 429); set `S2_API_KEY` if you have a key.
- First fetch of a paper takes ~15 s; after that it is served from the index. Failures are cached in `status.json` (network errors are not, so they can be retried).
- It uses the same converter and chunker as the offline scripts, so chunks are identical.
- If `ensure` is not `ok`, answer from the abstract (`anthology_abstracts`).

## 5. Router labels (`09_router_labels.py` → `data/processed/router_labels.csv`)

One row per QASPER question (5,049), official splits kept. Labels come from the first annotator; `annotator_agree` is True when all annotators imply the same route.

| route | meaning | train | dev | test |
|---|---|---|---|---|
| `single` | 1 evidence paragraph | 1,433 | 587 | 841 |
| `multi` | ≥2 evidence paragraphs | 805 | 296 | 438 |
| `none` | unanswerable | 272 | 95 | 139 |
| `direct` | answerable, no evidence cited | 83 | 27 | 33 |

Other columns: `needs_fulltext` (87.1% True: evidence is not in the abstract), `answer_type` (extractive 2,576 / abstractive 1,245 / yes_no 722 / none 506), `n_evidence`, `has_float_ev`.

- **The multi-paragraph share is 35.0%, not the 55.5% quoted in the proposal.** That figure probably counts across annotators or in another way. Check before citing it in the report.
- `direct` is only 2.8%, so classes are very imbalanced (as the proposal anticipated). Use class weights and per-class metrics, or merge `direct` into `single`.
- Annotators agree on the route for only 60.1% of multi-annotator questions, which caps how well any router can score.

## 6. Hierarchical full-text corpus: 10,679 most-cited AI papers

Course requirement: at least 10,000 papers. For hierarchical retrieval every paper also needs full text, so a paper found at level 1 can always be opened at level 2. Selection is by **citation count**, and the domain is **AI only**.

| Source | Papers | How selected | Full text from |
|---|---|---|---|
| `ai_top_cited` (`10_build_ai_corpus.py`) | 787 | OpenAlex works in subfields *Artificial Intelligence* (1702) + *Computer Vision & Pattern Recognition* (1707) with an arXiv version, sorted by `cited_by_count` (129,949 … ~3,000) | arXiv LaTeX (same converter as §1) |
| `acl_pilot` | 254 | the Anthology arXiv pilot | arXiv LaTeX |
| `litsearch_s2orc` (`12_litsearch_fulltext.py`) | 9,638 | LitSearch corpus (ACL Anthology + ICLR), sorted by Semantic Scholar citation count (176,652 … 72) | S2ORC/GROBID text shipped with LitSearch |
| **Total (deduplicated by title, LaTeX preferred)** | **10,679** | median 162 citations, 1966–2026 | |

Index sizes: `papers_abstracts` 10,679 vectors (title + abstract; first paragraph for the 247 papers with no abstract). `papers_fulltext` **739,151 chunks** (~69 per paper), stored as float16 (1.14 GB). fp16 gave identical top-20 results to fp32 on 8 test queries.

**Metadata** (`13_enrich_metadata.py`, written into both `meta.parquet` files without re-embedding, and into `papers.jsonl.gz` by `14_export_papers.py`):

| Field | Coverage | From |
|---|---|---|
| `anthology_id`, `anthology_url` | 7,707 papers (7,411 LitSearch, 254 pilot, 42 top-cited) | Semantic Scholar `externalIds.ACL` (7,417); exact title + year match (36) |
| `authors` | 99.9% | OpenAlex (top-cited), Anthology bib (pilot), Semantic Scholar (LitSearch: the S2ORC front matter with names was removed) |
| `publication_date` | 99.9% exact day | Semantic Scholar; falls back to the year |
| `cited_by_count` | 100% | OpenAlex for `ai_top_cited`, Semantic Scholar otherwise (`citation_source`); the two are not exactly comparable |
| `venue_short`, `field`, `tags` | 100% | from the Anthology ID (e.g. `P19-…` → ACL, `2020.emnlp-…` → EMNLP) or the venue name; `field` = NLP / Machine Learning (ICLR) / OpenAlex subfield; `tags` adds the OpenAlex topic when known |

210 S2ORC papers had an empty title; it is now filled from the Anthology / S2. Their abstract vectors were built without the title (not re-embedded).
6,036 entries of the Anthology BibTeX have no URL, so `anthology_papers.jsonl` uses their bibkey as `anthology_id` (e.g. `cho-etal-2014-learning`); these are not valid links and are never used for `anthology_url`.

**What happened along the way (worth a sentence in the report)**
- OpenAlex without an API key allows only page-based paging (≤10,000 results per query), so we page in citation bands. Filtering on `type:article|preprint` silently dropped half the top papers (Transformer, GPT-3, YOLO are `conference-paper`).
- `export.arxiv.org/src` truncates files at round MiB sizes, so we used `arxiv.org/src` with ≥3 s spacing.
- **arXiv returned HTTP 403 after ~800 papers.** We stopped and did not work around it. The rest of the corpus comes from LitSearch's S2ORC full text, which was already downloaded.
- S2ORC text cleaning: author/affiliation front matter is removed (no names or e-mails in chunks; 0/400 audited papers kept an e-mail). Captions are pulled out before cutting the bibliography (GROBID puts captions after references). Reference runs are removed wherever they appear. Residual reference-like paragraphs: 0.23% (400-paper audit). 93% of papers parse into ≥3 sections and ≥1,000 words.
- arXiv-sourced success rate: 96% of downloads converted (the rest are PDF-only, e.g. *Adam*, which we then got via S2ORC).

## 7. Open items
- Hand audit of 50 converted papers (proposal commitment). The pilot list is in `data/processed/arxiv_conversion_report.csv`.
- Add BM25 + cross-encoder reranker and re-measure on LitSearch.
- `data/` is about 6 GB (mostly `litsearch/corpus_clean.jsonl` full papers and the extracted arXiv tarballs). It is not in git. The prebuilt `data/vectordb/` + `anthology_papers.jsonl` are in the GitHub release `data-v1` (see README → Setup).
