"""Paper-level metadata for the hierarchical corpus, copied onto every chunk (no re-embedding).

For each of the 10,679 papers in papers_abstracts:
  anthology_id / anthology_url
      1. Semantic Scholar externalIds.ACL (authoritative); papers looked up by CorpusId (s2:<id>) or ARXIV:<id>.
      2. Fallback: exact normalized-title match against anthology_papers.jsonl (year within 1, unique title, and only
         entries with a real Anthology URL -- 6,036 bib entries carry just a bibkey, which is not a valid link).
  authors, publication_date        S2 (OpenAlex authors kept for ai_top_cited); date falls back to "<year>"
  cited_by_count, citation_source  OpenAlex for ai_top_cited, Semantic Scholar otherwise (filled where missing)
  title                            filled from the Anthology / S2 where the S2ORC record had none
  venue_short, field, tags         e.g. "ACL", "NLP", ["NLP", "ACL", <OpenAlex topic>]

S2 responses are cached in data/processed/s2_paper_meta.jsonl, so re-runs do not hit the API.

Writes: data/processed/anthology_id_map.csv, data/processed/papers_meta.parquet,
        and (with --patch) the paper-level columns into papers_abstracts/meta.parquet and papers_fulltext/meta.parquet.
Usage: python scripts/13_enrich_metadata.py [--patch]
"""
import argparse, json, os, re, time
from collections import defaultdict
from pathlib import Path

import pandas as pd, requests

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data/processed"
ABS = ROOT / "data/vectordb/papers_abstracts/meta.parquet"
FT = ROOT / "data/vectordb/papers_fulltext/meta.parquet"
CACHE = P / "s2_paper_meta.jsonl"
S2_FIELDS = "title,externalIds,citationCount,authors,publicationDate,year,venue"
REAL_ID = re.compile(r"^([A-Z]\d{2}-\d{4}|\d{4}\.[a-z0-9-]+\.\d+)$")   # P19-1001 / 2020.acl-main.703
# old-style Anthology letter -> venue; new-style IDs carry the venue ("2020.acl-main.703" -> ACL)
OLD = {"P": "ACL", "D": "EMNLP", "N": "NAACL", "C": "COLING", "E": "EACL", "Q": "TACL", "J": "CL", "L": "LREC",
       "S": "SemEval", "K": "CoNLL", "I": "IJCNLP", "W": "ACL Workshop", "H": "HLT", "A": "ANLP", "T": "TINLAP", "M": "MUC",
       "X": "Tutorial", "O": "ROCLING", "Y": "PACLIC", "U": "ALTA", "R": "RANLP", "F": "JEP/TALN", "Z": "Other"}
NEW = {"acl": "ACL", "emnlp": "EMNLP", "naacl": "NAACL", "coling": "COLING", "eacl": "EACL", "tacl": "TACL", "cl": "CL",
       "lrec": "LREC", "semeval": "SemEval", "conll": "CoNLL", "findings": "Findings", "ijcnlp": "IJCNLP",
       "aacl": "AACL", "wmt": "WMT", "starsem": "*SEM", "lrec-coling": "LREC-COLING"}


def norm(t):
    t = re.sub(r"\\[a-zA-Z]+|\\.|[{}]", "", t or "")      # drop LaTeX commands / accents / braces from bib titles
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def s2_lookup(paper_ids):
    """our id (s2:<corpusid> or arXiv id) -> S2 record; cached on disk."""
    cache = {}
    if CACHE.exists():
        for line in open(CACHE, encoding="utf-8"):
            d = json.loads(line)
            cache[d["paper_id"]] = d["s2"]
    todo = [p for p in paper_ids if p not in cache]
    hdr = {"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {}
    with open(CACHE, "a", encoding="utf-8") as f:
        for i in range(0, len(todo), 500):
            chunk = todo[i:i + 500]
            ids = [f"CorpusId:{c[3:]}" if c.startswith("s2:") else f"ARXIV:{c}" for c in chunk]
            for attempt in range(8):
                r = requests.post("https://api.semanticscholar.org/graph/v1/paper/batch",
                                  params={"fields": S2_FIELDS}, json={"ids": ids}, headers=hdr, timeout=90)
                if r.status_code == 200:
                    break
                time.sleep(5 * (attempt + 1))
            else:
                print(f"  S2 batch {i}: HTTP {r.status_code}, skipped (re-run to retry)")
                continue
            for c, rec in zip(chunk, r.json()):
                cache[c] = rec
                f.write(json.dumps({"paper_id": c, "s2": rec}) + "\n")
            print(f"  S2 {i + len(chunk)}/{len(todo)}", flush=True)
            time.sleep(1.1)
    return cache


def venue_short(aid, venue):
    if aid:
        m = re.match(r"^\d{4}\.([a-z0-9]+)", aid)
        if m:
            return NEW.get(m.group(1), m.group(1).upper())
        return OLD.get(aid[0], "ACL Anthology")
    v = (venue or "").lower()
    for k, s in (("learning representations", "ICLR"), ("neural information", "NeurIPS"), ("machine learning", "ICML"),
                 ("computer vision and pattern", "CVPR"), ("international conference on computer vision", "ICCV"),
                 ("european conference on computer vision", "ECCV"), ("aaai", "AAAI"), ("ijcai", "IJCAI"),
                 ("arxiv", "arXiv")):
        if k in v:
            return s
    return venue or ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--patch", action="store_true")
    args = ap.parse_args()
    meta = pd.read_parquet(ABS)
    anth = pd.read_json(P / "anthology_papers.jsonl", lines=True)
    anth_title = dict(zip(anth["anthology_id"], anth["title"]))
    by_title = defaultdict(list)
    for aid, t, y, url in zip(anth["anthology_id"], anth["title"], anth["year"], anth["url"]):
        if url:
            by_title[norm(t)].append((aid, y))

    s2 = s2_lookup(meta["paper_id"].tolist())
    rec = lambda pid: s2.get(pid) or {}

    # --- Anthology IDs
    res = {}
    for pid, aid, src in zip(meta["paper_id"], meta["anthology_id"].fillna(""), meta["source"]):
        if aid and src == "acl_pilot":   # pilot papers were sampled from the Anthology (keeps re-runs idempotent)
            res[pid] = (aid, "existing")
    for pid in meta["paper_id"]:
        acl = (rec(pid).get("externalIds") or {}).get("ACL")
        if pid not in res and acl and REAL_ID.match(acl):
            res[pid] = (acl, "s2_externalIds")
    for pid, t, y in zip(meta["paper_id"], meta["title"], meta["year"]):
        if pid in res:
            continue
        cands = by_title.get(norm(t), [])
        if pd.notna(y):
            cands = [(a, ay) for a, ay in cands if pd.isna(ay) or abs(int(ay) - int(y)) <= 1]
        if len(cands) == 1 and len(norm(t)) >= 15:
            res[pid] = (cands[0][0], "title_match")
    amap = pd.DataFrame([(p, a, m) for p, (a, m) in res.items()], columns=["paper_id", "anthology_id", "method"])
    amap.to_csv(P / "anthology_id_map.csv", index=False)
    print(f"Anthology IDs: {len(amap)} of {len(meta)} papers"); print(amap["method"].value_counts().to_string())

    # --- other paper-level fields
    aid = meta["paper_id"].map(dict(zip(amap["paper_id"], amap["anthology_id"]))).fillna("")
    meta["anthology_id"] = aid
    meta["anthology_url"] = aid.map(lambda a: f"https://aclanthology.org/{a}" if a else "")
    empty = meta["title"].fillna("").str.strip() == ""
    meta.loc[empty, "title"] = [re.sub(r"[{}]", "", anth_title.get(a, "")) or rec(p).get("title") or ""
                                for p, a in zip(meta.loc[empty, "paper_id"], aid[empty])]
    meta["authors"] = [list(a) if a is not None and len(a) else [x["name"] for x in (rec(p).get("authors") or [])]
                       for p, a in zip(meta["paper_id"], meta["authors"])]
    # Anthology bib authors are "Last, First": normalize to "First Last" like OpenAlex / S2
    meta["authors"] = [[" ".join(reversed(n.split(", ", 1))) if n.count(", ") == 1 else n for n in a] for a in meta["authors"]]
    meta["year"] = [y if pd.notna(y) else rec(p).get("year") for p, y in zip(meta["paper_id"], meta["year"])]
    meta["publication_date"] = [rec(p).get("publicationDate") or (str(int(y)) if pd.notna(y) else "")
                                for p, y in zip(meta["paper_id"], meta["year"])]
    miss = meta["cited_by_count"].isna()
    if miss.any():
        meta.loc[miss, "cited_by_count"] = [rec(p).get("citationCount") for p in meta.loc[miss, "paper_id"]]
    meta["citation_source"] = meta["source"].map({"ai_top_cited": "openalex"}).fillna("semantic_scholar")
    meta["venue"] = [v or rec(p).get("venue") or "" for p, v in zip(meta["paper_id"], meta["venue"].fillna(""))]
    meta["venue_short"] = [venue_short(a, v) for a, v in zip(aid, meta["venue"])]
    meta["field"] = [s if src == "ai_top_cited" else ("Machine Learning" if vs == "ICLR" else "NLP")
                     for src, s, vs in zip(meta["source"], meta["subfield"], meta["venue_short"])]
    meta["tags"] = [[t for t in dict.fromkeys([f, vs, tp]) if t] for f, vs, tp in
                    zip(meta["field"], meta["venue_short"], meta["topic"].fillna(""))]
    for c, ok in (("authors", meta["authors"].map(len) > 0), ("publication_date", meta["publication_date"] != ""),
                  ("cited_by_count", meta["cited_by_count"].notna()), ("title", meta["title"].str.strip() != "")):
        print(f"  {c:17s} {ok.mean():.1%}")
    print(meta["venue_short"].value_counts().head(12).to_string())

    cols = ["paper_id", "title", "authors", "year", "publication_date", "venue", "venue_short", "field", "tags",
            "cited_by_count", "citation_source", "anthology_id", "anthology_url"]
    meta[cols].to_parquet(P / "papers_meta.parquet", index=False)
    if args.patch:
        meta.to_parquet(ABS, index=False)
        ft = pd.read_parquet(FT)
        ft = ft.drop(columns=[c for c in cols if c != "paper_id" and c in ft.columns])
        ft = ft.merge(meta[cols], on="paper_id", how="left", validate="many_to_one")   # merge keeps left row order
        ft.to_parquet(FT, index=False)
        print(f"patched papers_abstracts ({len(meta)}) and papers_fulltext ({len(ft)}) meta; row order unchanged")


if __name__ == "__main__":
    main()
