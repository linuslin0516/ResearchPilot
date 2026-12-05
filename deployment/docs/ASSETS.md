[English](ASSETS.md) | [简体中文](ASSETS.zh-CN.md)

# Runtime assets and provenance

Required mounted layout (paths may be overridden):

```text
data/
├── vectordb/
│   ├── papers_abstracts/{config.json,meta.parquet,index.faiss}
│   └── papers_fulltext_384/{config.json,meta.parquet,index.faiss}
├── processed/papers_meta.parquet
└── papers.jsonl.gz
```

The last file is the shared original corpus for provenance/rebuilding, not read by the query path. Abstract metadata is required even with abstract dense off, because method localization and lexical recall use it. The abstract FAISS index is only read when abstract dense is enabled. Metadata supplies author, publication date and original links. Full-text metadata supplies `paper_id`, `chunk_id`, title, section and exact evidence text.

The accepted A/B run used the original data-v2 10,679-paper corpus and **419,133** full-text vectors with `section-384-hdremb`, BGE-base-en-v1.5, 768 dimensions, header+body embeddings, body evidence, 48-token long-paragraph overlap. It did not use the later title-corrected corpus. [Expected settings](../configs/assets.json) identify the baseline; the preflight script validates actual assets and can record their SHA256 checksums. Preserve that generated manifest with each cloud deployment.

The original release is [data-v2](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2). Its default full-text index is the older 192 version: **do not rename it to 384**. Use the existing separately built 384 assets for exact Group A reproduction. They are not duplicated into the code folder, automatically rebuilt, or uploaded during this reorganization.

Existing [title-corrected LFS assets](../../data/releases/data-v2-titlefix-1606-09375-v1/manifest.json) remain at their original paths, with their checksum manifest. They are a distinct asset version. Using them requires explicitly recording that version and its acceptance; historical A/B percentages cannot simply be assigned to that corpus version.

No automatic download script can select an exact original 384 release URL because no such published URL has been established here. Transfer the existing original 384 index, matching abstracts and metadata to the cloud, then run `scripts/check_assets.py --hashes --output /path/to/asset-manifest.json`. This checks the files against the original A/B asset hashes without modifying them or starting inference. The output manifest must be a new file; mismatching assets fail explicitly.
