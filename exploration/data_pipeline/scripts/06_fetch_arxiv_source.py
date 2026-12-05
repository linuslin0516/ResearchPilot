"""Pilot: map Anthology papers -> arXiv IDs and download their LaTeX source (e-print).

Step 1  sample N Anthology papers (default 1000, stratified by year, 2015+ where arXiv coverage is high)
Step 2  Semantic Scholar /paper/batch (ACL:<anthology_id>) -> externalIds.ArXiv   (500 ids per call)
Step 3  https://arxiv.org/e-print/<arxiv_id>, 3 s between requests (arXiv bulk-access etiquette)
        saved to data/raw/arxiv_src/<arxiv_id>.tar.gz (or .gz / .pdf when no LaTeX exists)

Outputs: data/processed/arxiv_pilot_map.csv (anthology_id, arxiv_id, status)
Resumable: already-downloaded files are skipped.
"""
import argparse, csv, gzip, json, random, time
from pathlib import Path

import pandas as pd, requests

ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = ROOT / "data/raw/arxiv_src"
MAP = ROOT / "data/processed/arxiv_pilot_map.csv"
UA = {"User-Agent": "researchpilot-course-project/0.1 (academic, non-commercial)"}


def sample(n, seed=0):
    df = pd.read_json(ROOT / "data/processed/anthology_papers.jsonl", lines=True)
    df = df[(df["year"] >= 2015) & (df["abstract"].str.len() > 0)]
    per_year = max(1, n // df["year"].nunique())
    s = df.groupby("year", group_keys=False).apply(lambda g: g.sample(min(len(g), per_year), random_state=seed))
    if len(s) < n:
        s = pd.concat([s, df.drop(s.index).sample(n - len(s), random_state=seed)])
    return s.head(n)["anthology_id"].tolist()


def map_arxiv(ids):
    out = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for attempt in range(6):
            r = requests.post("https://api.semanticscholar.org/graph/v1/paper/batch",
                              params={"fields": "externalIds"}, json={"ids": [f"ACL:{a}" for a in chunk]},
                              headers=UA, timeout=60)
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1)); continue
            r.raise_for_status(); break
        for aid, rec in zip(chunk, r.json()):
            out[aid] = ((rec or {}).get("externalIds") or {}).get("ArXiv")
        time.sleep(1.5)
    return out


def sniff(b: bytes):
    if b[:2] == b"\x1f\x8b":
        try:
            inner = gzip.decompress(b)[:262]
        except Exception:
            return ".gz"
        return ".tar.gz" if inner[257:262] == b"ustar" else ".tex.gz"
    if b[:4] == b"%PDF":
        return ".pdf"
    return ".bin"


def download(arxiv_id):
    stem = arxiv_id.replace("/", "_")
    have = list(SRC_DIR.glob(stem + ".*"))
    if have:
        return "cached:" + have[0].suffix
    r = requests.get(f"https://arxiv.org/e-print/{arxiv_id}", headers=UA, timeout=120)
    if r.status_code != 200:
        return f"http_{r.status_code}"
    ext = sniff(r.content)
    (SRC_DIR / (stem + ext)).write_bytes(r.content)
    return "ok" + ext


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=1000)
    ap.add_argument("--delay", type=float, default=3.0)
    a = ap.parse_args()
    SRC_DIR.mkdir(parents=True, exist_ok=True)

    if MAP.exists():
        rows = list(csv.DictReader(MAP.open(encoding="utf-8")))
    else:
        ids = sample(a.n)
        m = map_arxiv(ids)
        rows = [{"anthology_id": k, "arxiv_id": v or "", "status": "" if v else "no_arxiv"} for k, v in m.items()]
        print(f"mapped {sum(bool(r['arxiv_id']) for r in rows)}/{len(rows)} to arXiv", flush=True)

    todo = [r for r in rows if r["arxiv_id"] and not r["status"].startswith(("ok", "cached"))]
    for i, r in enumerate(todo, 1):
        try:
            r["status"] = download(r["arxiv_id"])
        except Exception as e:
            r["status"] = f"error:{type(e).__name__}"
        if i % 50 == 0 or i == len(todo):
            with MAP.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=["anthology_id", "arxiv_id", "status"]); w.writeheader(); w.writerows(rows)
            print(f"{i}/{len(todo)} downloaded", flush=True)
        if not r["status"].startswith("cached"):
            time.sleep(a.delay)
    with MAP.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["anthology_id", "arxiv_id", "status"]); w.writeheader(); w.writerows(rows)
    st = pd.Series([r["status"].split(":")[0].split(".")[0] if r["status"] else "" for r in rows]).value_counts()
    print(st.to_string())


if __name__ == "__main__":
    main()
