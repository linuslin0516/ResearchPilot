"""Export the hierarchical corpus as one dataset file: data/processed/papers.jsonl.gz

One JSON object per paper, same papers and same order as papers_abstracts (row i = vector i there):
  paper_id, source, title, authors, year, publication_date, venue, venue_short, field, tags,
  cited_by_count, citation_source, anthology_id, anthology_url, openalex_id, corpusid,
  abstract, full_text: [{section_name, paragraphs: [str]}], figures_and_tables: [{caption, ...}]
full_text uses the QASPER layout, i.e. exactly what the chunker read to build papers_fulltext.

Run after 04 (papers_*) and 13 --patch.  Usage: python scripts/14_export_papers.py
"""
import gzip, json
from pathlib import Path

import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
P = ROOT / "data/processed"
SOURCES = {"ai_top_cited": "ai_fulltext.jsonl", "acl_pilot": "arxiv_fulltext.jsonl",
           "litsearch_s2orc": "litsearch_fulltext.jsonl"}
COLS = ["paper_id", "source", "title", "authors", "year", "publication_date", "venue", "venue_short", "field", "tags",
        "cited_by_count", "citation_source", "anthology_id", "anthology_url", "openalex_id", "corpusid", "abstract"]


def plain(v):
    if isinstance(v, np.ndarray):
        return [plain(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else (int(v) if float(v).is_integer() else float(v))
    return v


def main():
    meta = pd.read_parquet(ROOT / "data/vectordb/papers_abstracts/meta.parquet")
    want = {src: set(meta.loc[meta["source"] == src, "paper_id"]) for src in SOURCES}
    body = {}
    for src, fn in SOURCES.items():
        for line in open(P / fn, encoding="utf-8"):
            d = json.loads(line)
            pid = d["arxiv_id"] if "arxiv_id" in d else f"s2:{d['corpusid']}"
            if pid in want[src] and pid not in body:
                body[pid] = {"full_text": d["full_text"], "figures_and_tables": d.get("figures_and_tables", [])}
    out = P / "papers.jsonl.gz"
    n_missing = 0
    with gzip.open(out, "wt", encoding="utf-8") as f:
        for r in meta[COLS].itertuples(index=False):
            rec = {c: plain(v) for c, v in zip(COLS, r)}
            b = body.get(rec["paper_id"])
            n_missing += b is None
            rec.update(b or {"full_text": [], "figures_and_tables": []})
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"wrote {out.relative_to(ROOT)}: {len(meta)} papers, {n_missing} without full text, "
          f"{out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
