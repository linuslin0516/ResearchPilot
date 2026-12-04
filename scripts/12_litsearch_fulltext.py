"""Full text from the LitSearch corpus (ACL Anthology + ICLR papers, S2ORC/GROBID text), ranked by influence.

Why: arXiv blocked bulk source downloads (HTTP 403) after ~800 papers. LitSearch's corpus_clean already
ships full text for 64,183 AI papers, so we take the most-cited ones from there.

  stage 1  citations : global citation counts from Semantic Scholar /paper/batch (CorpusId:...);
                       papers S2 does not return fall back to in-corpus citation counts.
                       -> data/processed/litsearch_citations.csv
  stage 2  convert   : top --n papers by citations -> QASPER-style JSON (front matter with author names /
                       emails removed, references cut, figure debris dropped)
                       -> data/processed/litsearch_fulltext.jsonl

Usage: python scripts/12_litsearch_fulltext.py citations
       python scripts/12_litsearch_fulltext.py convert --n 9500
"""
import argparse, collections, csv, json, os, re, time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data/raw/litsearch/corpus_clean.jsonl"
CIT = ROOT / "data/processed/litsearch_citations.csv"
OUT = ROOT / "data/processed/litsearch_fulltext.jsonl"
UA = {"User-Agent": "researchpilot-course-project/0.1 (academic, non-commercial)"}


def load():
    return [json.loads(l) for l in open(CORPUS, encoding="utf-8")]


# ------------------------------------------------------------------ stage 1
def citations():
    rows = load()
    incorpus = collections.Counter(c for r in rows for c in set(r["citations"] or []))
    ids = [r["corpusid"] for r in rows]
    s2 = {}
    if CIT.exists():
        for r in csv.DictReader(CIT.open(encoding="utf-8")):
            if r["s2_citations"]:
                s2[int(r["corpusid"])] = (int(r["s2_citations"]), int(r["s2_influential"] or 0), r["year"], r["venue"])
    todo = [i for i in ids if i not in s2]
    headers = {**UA, **({"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {})}
    for k in range(0, len(todo), 500):
        batch = todo[k:k + 500]
        for attempt in range(8):
            r = requests.post("https://api.semanticscholar.org/graph/v1/paper/batch",
                              params={"fields": "citationCount,influentialCitationCount,year,venue"},
                              json={"ids": [f"CorpusId:{i}" for i in batch]}, headers=headers, timeout=120)
            if r.status_code == 200:
                break
            time.sleep(min(60, 5 * 2 ** attempt))
        if r.status_code != 200:
            print(f"S2 unavailable ({r.status_code}) after retries at batch {k // 500}; using in-corpus counts for the rest")
            break
        for i, rec in zip(batch, r.json()):
            if rec:
                s2[i] = (rec.get("citationCount") or 0, rec.get("influentialCitationCount") or 0,
                         rec.get("year") or "", rec.get("venue") or "")
        print(f"batch {k // 500 + 1}/{(len(todo) + 499) // 500}: have {len(s2)} S2 counts", flush=True)
        time.sleep(3)
    with CIT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["corpusid", "title", "s2_citations", "s2_influential", "incorpus_citations", "year", "venue"])
        w.writeheader()
        for r in rows:
            c = s2.get(r["corpusid"])
            w.writerow({"corpusid": r["corpusid"], "title": r["title"], "s2_citations": c[0] if c else "",
                        "s2_influential": c[1] if c else "", "incorpus_citations": incorpus.get(r["corpusid"], 0),
                        "year": c[2] if c else "", "venue": c[3] if c else ""})
    print(f"S2 counts for {len(s2)}/{len(rows)} papers -> {CIT}")


# ------------------------------------------------------------------ stage 2
HEADING = re.compile(r"^(?:(?:[A-Z]|\d+)(?:\.\d+)*\.?\s+)?[A-Z][A-Za-z0-9 ,:;&\-()'/+?]*$")
CAPTION = re.compile(r"^(Figure|Fig\.|Table)\s*\d+\s*[.:]")
REF_HEAD = re.compile(r"^(references|bibliography|reference)$", re.I)
REF_LIKE = re.compile(r"((19|20)\d\d)")
REF_CUE = re.compile(r"(Proceedings|In |arXiv|Journal|Conference|pp\.|pages \d|Workshop|Transactions|Association for|Chapter of the)")
EMAIL = re.compile(r"\S+@\S+\.\w+")
NAME = re.compile(r"\b[A-Z][a-z]+(?:[ -][A-Z]\.?)*\s+[A-Z][a-z]+\b")
norm = lambda s: re.sub(r"\s+", " ", s).strip()


def ref_like(b):
    """A bibliography entry: has a year and either a venue cue or several person names, and is short."""
    if len(b.split()) > 150 or not REF_LIKE.search(b):
        return False
    return bool(REF_CUE.search(b)) or len(NAME.findall(b)) >= 2


def parse(full, abstract):
    blocks = [norm(b) for b in re.split(r"\n\s*\n", full) if b.strip()]
    # 1) drop front matter (title, authors, affiliations, e-mails): start after the abstract
    start = 0
    key = norm(abstract)[:60]
    if key:
        for i, b in enumerate(blocks):
            if key and key in b:
                start = i + 1; break
    if start == 0:  # no abstract match: skip until the first long paragraph
        start = next((i for i, b in enumerate(blocks) if len(b.split()) >= 60), 0)
    blocks = blocks[start:]
    # GROBID text puts figure/table captions after the bibliography: pull them out first
    caps = [{"caption": re.sub(r"^((?:Figure|Fig\.|Table)\s*\d+)\s*[:.]\s*\d*", r"\1: ", b)} for b in blocks if CAPTION.match(b)]
    blocks = [b for b in blocks if not CAPTION.match(b)]
    # 2) cut references: explicit heading, else a trailing run of reference-looking blocks
    cut = next((i for i, b in enumerate(blocks) if REF_HEAD.match(b)), None)
    if cut is not None:
        blocks = blocks[:cut]
    # GROBID often has no "References" heading and may put appendices after the bibliography:
    # drop every run of >= 3 reference-like blocks (short non-reference fragments inside a run go too)
    flags = [ref_like(b) for b in blocks]
    drop, i = set(), 0
    while i < len(blocks):
        if not flags[i]:
            i += 1; continue
        j, last_ref = i, i
        while j < len(blocks) and (flags[j] or len(blocks[j].split()) < 40):
            if flags[j]:
                last_ref = j
            j += 1
        if sum(flags[i:last_ref + 1]) >= 3:
            drop.update(range(i, last_ref + 1))
        i = last_ref + 1
    blocks = [b for k, b in enumerate(blocks) if k not in drop]
    # 3) sections / paragraphs / captions
    sections, cur, paras = [], "Introduction", []
    for i, b in enumerate(blocks):
        nxt = blocks[i + 1] if i + 1 < len(blocks) else ""
        is_head = (len(b.split()) <= 12 and not b.endswith(".") and HEADING.match(b) and len(nxt.split()) >= 25)
        if is_head:
            if paras:
                sections.append({"section_name": cur, "paragraphs": paras})
            cur, paras = b.title() if b.isupper() else b, []
            continue
        if EMAIL.search(b):  # author / affiliation footnotes: drop short ones, scrub addresses otherwise
            if len(b.split()) < 40:
                continue
            b = norm(EMAIL.sub("", b))
        if len(b.split()) >= 15:  # drops figure / table debris
            paras.append(b)
    if paras:
        sections.append({"section_name": cur, "paragraphs": paras})
    return sections, caps


def convert(n):
    rows = {r["corpusid"]: r for r in load()}
    cit = list(csv.DictReader(CIT.open(encoding="utf-8")))
    score = lambda r: (int(r["s2_citations"]) if r["s2_citations"] else -1, int(r["incorpus_citations"]))
    cit.sort(key=score, reverse=True)
    ok = skipped = 0
    with OUT.open("w", encoding="utf-8") as f:
        for c in cit:
            if ok >= n:
                break
            r = rows[int(c["corpusid"])]
            if not r["full_paper"]:
                skipped += 1; continue
            secs, caps = parse(r["full_paper"], r["abstract"] or "")
            nw = sum(len(p.split()) for s in secs for p in s["paragraphs"])
            if nw < 1000 or len(secs) < 3:
                skipped += 1; continue
            f.write(json.dumps({"corpusid": r["corpusid"], "title": r["title"], "abstract": r["abstract"] or "",
                                "year": int(c["year"]) if c["year"] else None, "venue": c["venue"],
                                "cited_by_count": int(c["s2_citations"]) if c["s2_citations"] else None,
                                "incorpus_citations": int(c["incorpus_citations"]),
                                "full_text": secs, "figures_and_tables": caps}, ensure_ascii=False) + "\n")
            ok += 1
    last = cit[ok + skipped - 1]
    print(f"converted {ok} papers (skipped {skipped} too short / unparsable); citation floor = {last['s2_citations'] or 'n/a'} (S2), {last['incorpus_citations']} (in-corpus)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("citations")
    c = sub.add_parser("convert"); c.add_argument("--n", type=int, default=9500)
    a = ap.parse_args()
    citations() if a.cmd == "citations" else convert(a.n)
