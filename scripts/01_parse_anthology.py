"""Parse ACL Anthology bulk BibTeX (anthology+abstracts.bib.gz) into JSONL.

Output: data/processed/anthology_papers.jsonl  (one paper per line)
Filters out non-paper entries: @proceedings volumes and front matter (IDs ending in ".0" / "-0").
"""
import gzip, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/anthology+abstracts.bib.gz"
OUT = ROOT / "data/processed/anthology_papers.jsonl"

ENTRY_START = re.compile(r"^@(\w+)\{([^,]+),\s*$")
FIELD = re.compile(r'^\s+(\w+)\s*=\s*(.*)$')


def clean(v: str) -> str:
    v = v.strip().rstrip(",").strip()
    if v.startswith('"') and v.endswith('"'):
        v = v[1:-1]
    elif v.startswith("{") and v.endswith("}"):
        v = v[1:-1]
    v = re.sub(r"\\[a-zA-Z]+\{([^{}]*)\}", r"\1", v)   # \emph{x} -> x
    v = v.replace("{", "").replace("}", "").replace("\\&", "&")
    return re.sub(r"\s+", " ", v).strip()


def iter_entries(lines):
    cur, field, buf = None, None, []
    for line in lines:
        m = ENTRY_START.match(line)
        if m:
            cur = {"_type": m.group(1).lower(), "_key": m.group(2)}
            field, buf = None, []
            continue
        if cur is None:
            continue
        if line.strip() == "}":
            if field:
                cur[field] = clean(" ".join(buf))
            yield cur
            cur, field, buf = None, None, []
            continue
        fm = FIELD.match(line)
        if fm and (field is None or "".join(buf).count('"') % 2 == 0):
            if field:
                cur[field] = clean(" ".join(buf))
            field, buf = fm.group(1).lower(), [fm.group(2)]
        elif field:
            buf.append(line.strip())


def main():
    n_all = n_kept = n_abs = 0
    types = {}
    with gzip.open(SRC, "rt", encoding="utf-8") as f, OUT.open("w", encoding="utf-8") as out:
        for e in iter_entries(f):
            n_all += 1
            types[e["_type"]] = types.get(e["_type"], 0) + 1
            url = e.get("url", "")
            aid = url.rstrip("/").split("/")[-1] if url else e["_key"]
            if e["_type"] == "proceedings" or re.search(r"[.-]0+$", aid):
                continue
            rec = {
                "anthology_id": aid,
                "bibkey": e["_key"],
                "type": e["_type"],
                "title": e.get("title", ""),
                "authors": [a.strip() for a in e.get("author", "").split(" and ") if a.strip()],
                "year": int(e["year"]) if e.get("year", "").isdigit() else None,
                "venue": e.get("booktitle") or e.get("journal", ""),
                "publisher": e.get("publisher", ""),
                "url": url,
                "doi": e.get("doi", ""),
                "abstract": e.get("abstract", ""),
            }
            n_kept += 1
            n_abs += bool(rec["abstract"])
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"entries={n_all} kept_papers={n_kept} with_abstract={n_abs} ({n_abs/max(n_kept,1):.1%})")
    print("types:", dict(sorted(types.items(), key=lambda x: -x[1])))


if __name__ == "__main__":
    main()
