[English](EMBEDDING_TITLEFIX_1606_09375.md) | [简体中文](EMBEDDING_TITLEFIX_1606_09375.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# Embedding title repair: arXiv:1606.09375

The title of one data-v2 paper contained 30,931 characters, including unrelated title text and a copy of paper content. BGE's 512-token truncation therefore discarded the useful passage content. This release corrects that title in separate copies of the 192, 384 and abstract indexes, recomputing only 94 affected vectors.

Verified title: **Convolutional Neural Networks on Graphs with Fast Localized Spectral Filtering**. Sources: [arXiv metadata](https://arxiv.org/abs/1606.09375), [arXiv HTML](https://arxiv.org/html/1606.09375v3). The original abstract and section organization agree with these sources. This patch changes only the title and embedding headers; it is not a general corpus-cleaning pass.

## Versions and downloads

On the `Michael` branch, the corrected assets are also tracked directly under
[`data/releases/data-v2-titlefix-1606-09375-v1`](../../data/releases/data-v2-titlefix-1606-09375-v1).
Run `git lfs pull --include="data/releases/data-v2-titlefix-1606-09375-v1/**"` to download the four compressed files.
The current branch's `data/releases` directory contains only the repaired version;
historical original versions remain available through the Releases below and Git history.

| Version | Contents | Intended use |
| --- | --- | --- |
| [data-v2](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2) | Original 192 index, original abstracts and original raw corpus | Preserve the historical baseline; unchanged |
| [data-v2-section384-original-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2-section384-original-v1) | `papers_fulltext_384_original_v1.tar.gz` | Original 384 counterpart; retains the known title anomaly |
| [data-v2-titlefix-1606-09375-v1](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2-titlefix-1606-09375-v1) | Three `*_titlefix_v1.tar.gz` indexes and `papers_titlefix_1606_09375.jsonl.gz` | Synchronized corrected 192/384 comparison and corrected abstracts |

For a corrected comparison, use **both corrected fulltext indexes with the corrected abstracts**. Do not compare a corrected 384 index against the original 192 index. Previously published experiment scores describe the original versions; this repair does not rerun or relabel those experiments.

Download the assets and verify `SHA256SUMS.txt` before extracting. Each archive has a unique top-level folder, so originals and repaired indexes can coexist. Extract all three repaired archives into the same directory and put the corrected corpus beside those folders. Metadata and vector row order remain aligned. Explicitly choose the desired index directory when loading FAISS; this release does not switch a running application's index or modify its LLM service.

## Scope and validation

| Index | Total vectors | Recomputed | Target inputs over 512 before → after | Maximum target input after |
| --- | ---: | ---: | ---: | ---: |
| Abstracts | 10,679 | 1 | 1 → 0 | 178 tokens |
| Fulltext 192 | 739,151 | 58 | 58 → 0 | 355 tokens |
| Fulltext 384 | 419,133 | 35 | 35 → 0 | 411 tokens |

- All 10,679 papers remain present. No row, chunk ID, span, section, author, date, year or source field is changed.
- The target paper's 9 figure/table captions retain their text and boundaries. Their shared title prefix is corrected, so their affected vectors are included in the 58/35 counts. No long-caption splitting or general truncation-policy change is included.
- The other 1,115 over-limit inputs in the original 384 corpus remain unchanged (1,150 original over-limit inputs minus this paper's 35). Other papers' caption truncation remains a separate issue.
- Original input files retain their SHA-256 hashes. All vector codes outside the affected rows are byte-identical, verified again after writing and reloading FAISS.
- Persisted metadata is checked column by column; differences are limited to the target title and header. The corrected raw corpus differs in exactly one paper's `title`; all other decompressed lines are byte-identical.
- BGE remains `BAAI/bge-base-en-v1.5`, CUDA float16, normalized 768-dimensional embeddings and 512-token inputs. Fulltext storage remains FAISS fp16 scalar quantization; abstracts remain float32 `IndexFlatIP`.
- Query smoke test: “How do fast localized spectral filters implement convolutional neural networks on graphs?” The corrected paper ranks first in all three indexes. This is a smoke test, not a retrieval benchmark.
- Local repair and verification took approximately 43 seconds, including corpus rewriting and file I/O. This is not a full-corpus embedding runtime.

Each repaired archive contains `replacement_vectors.npz` (only affected row numbers and replacement embeddings) and `repair_report.json`. The top-level release report records hashes, row IDs, token counts and query hits. Original artifacts remain available separately; no data-v2 asset is overwritten.

## Reproduce

Use an environment with FAISS, PyArrow, NumPy, PyTorch and SentenceTransformers. Supply the original assets and 384 build under the same source-root layout used by the project:

```text
data/raw/section384/papers.jsonl.gz
data/raw/section384/baseline/papers_abstracts/{index.faiss,meta.parquet,config.json}
data/raw/section384/baseline/papers_fulltext/{index.faiss,meta.parquet,config.json}
data/vectordb/papers_fulltext_384/{index.faiss,meta.parquet,config.json,...}
```

```powershell
python scripts/repair_embedding_title.py --source-root PATH_TO_ORIGINAL_PROJECT
python scripts/package_embedding_titlefix.py --source-root PATH_TO_ORIGINAL_PROJECT
```

The repair script requires CUDA, refuses to overwrite its output directory and does not write to the source indexes. Only the affected paper is encoded. Packaging verifies archive members against source-file hashes and checks the persisted raw-corpus difference independently.
