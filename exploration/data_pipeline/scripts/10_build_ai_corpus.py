"""Build the full-text AI corpus: most-cited AI papers (OpenAlex) that have arXiv LaTeX source.

Every paper in this corpus has BOTH an abstract and full text, so hierarchical retrieval
(abstract layer -> full-text layer) never hits a paper without full text.

  stage 1  candidates : OpenAlex works in subfields Artificial Intelligence (1702) and
                        Computer Vision & Pattern Recognition (1707) with an arXiv location,
                        sorted by cited_by_count desc, de-duplicated by arXiv ID
                        -> data/processed/ai_candidates.jsonl
  stage 2  fetch      : export.arxiv.org/e-print/<id>, >= 3 s between requests (arXiv robot policy),
                        extract *.tex only, LaTeX -> QASPER-style JSON (same converter as 07),
                        until --target papers converted OK
                        -> data/processed/ai_fulltext.jsonl  (+ ai_fetch_status.csv, resumable)

Usage:
  python scripts/10_build_ai_corpus.py candidates --n 14000
  python scripts/10_build_ai_corpus.py fetch --target 10000        # ~9 h, safe to stop/restart
"""
import argparse, csv, gzip, importlib.util, io, json, os, re, shutil, sys, tarfile, time, zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[3]
PROC = ROOT / "data/processed"
CAND = PROC / "ai_candidates.jsonl"
OUT = PROC / "ai_fulltext.jsonl"
STATUS = PROC / "ai_fetch_status.csv"
SRC = ROOT / "data/raw/ai_arxiv_src"
TMP = ROOT / "data/raw/ai_arxiv_tmp"
UA = {"User-Agent": "researchpilot-course-project/0.1 (academic, non-commercial)"}
SUBFIELDS = "1702|1707"
ARXIV_SOURCE = "S4306400194"
MIN_INTERVAL = 3.0
ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/([a-z\-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})", re.I)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------ stage 1
def abstract_from_inverted(inv):
    if not inv:
        return ""
    pos = sorted((p, w) for w, ps in inv.items() for p in ps)
    return " ".join(w for _, w in pos)


def _openalex_page(page, max_cited):
    """Page-based paging (cursor paging needs an API key). OpenAlex caps page paging at 10,000 results,
    so deeper ranks are reached by re-querying with cited_by_count below the previous floor."""
    flt = f"primary_topic.subfield.id:{SUBFIELDS},locations.source.id:{ARXIV_SOURCE},type:article|preprint|conference-paper|review"
    if max_cited is not None:
        flt += f",cited_by_count:<{max_cited + 1}"
    params = {"filter": flt, "sort": "cited_by_count:desc", "per_page": 200, "page": page,
              "select": "id,title,publication_year,cited_by_count,locations,primary_topic,abstract_inverted_index,authorships,primary_location"}
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    for attempt in range(5):
        r = requests.get("https://api.openalex.org/works", headers=UA, timeout=60, params=params)
        if r.status_code == 200:
            return r.json()["results"]
        log(f"OpenAlex {r.status_code} on page {page}; retrying")
        time.sleep(5 * (attempt + 1))
    r.raise_for_status()


def candidates(n):
    seen, rows, page, max_cited = set(), [], 0, None
    if CAND.exists():
        CAND.unlink()
    while len(rows) < n:
        page += 1
        if page > 50:  # 50 x 200 = 10,000 cap: restart below the current citation floor
            floor = rows[-1]["cited_by_count"]
            if max_cited == floor:
                raise SystemExit(f"more than 10,000 works tie at {floor} citations; cannot page further")
            max_cited, page = floor, 1
            log(f"10k paging cap reached; continuing with cited_by_count <= {floor}")
        results = _openalex_page(page, max_cited)
        if not results:
            break
        with CAND.open("a", encoding="utf-8") as f:
            for w in results:
                ax = None
                for loc in w.get("locations") or []:
                    for u in (loc.get("landing_page_url"), loc.get("pdf_url")):
                        m = ARXIV_RE.search(u or "")
                        if m:
                            ax = m.group(1); break
                    if ax:
                        break
                if not ax or ax in seen or not w.get("title"):
                    continue
                seen.add(ax)
                pl = (w.get("primary_location") or {}).get("source") or {}
                rec = {"arxiv_id": ax, "openalex_id": w["id"].rsplit("/", 1)[-1], "title": w["title"],
                       "year": w.get("publication_year"), "cited_by_count": w.get("cited_by_count", 0),
                       "subfield": ((w.get("primary_topic") or {}).get("subfield") or {}).get("display_name", ""),
                       "topic": (w.get("primary_topic") or {}).get("display_name", ""),
                       "venue": pl.get("display_name", ""),
                       "authors": [a["author"]["display_name"] for a in (w.get("authorships") or [])[:20]],
                       "abstract": abstract_from_inverted(w.get("abstract_inverted_index"))}
                rows.append(rec)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if page % 10 == 0:
            log(f"page {page}: {len(rows)} unique arXiv candidates, last cited_by_count={rows[-1]['cited_by_count']}")
        time.sleep(0.2)
    log(f"done: {len(rows)} candidates (citations {rows[0]['cited_by_count']} .. {rows[-1]['cited_by_count']})")


# ------------------------------------------------------------------ stage 2
import functools


@functools.lru_cache(maxsize=1)
def _latex():
    spec = importlib.util.spec_from_file_location("rp_latex", ROOT / "exploration/data_pipeline/scripts/07_latex_to_json.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def sniff(b):
    if b[:2] == b"\x1f\x8b":
        try:
            inner = gzip.decompress(b)
        except Exception:
            return "bad_gzip", None
        return ("tar", inner) if inner[257:262] == b"ustar" else ("tex", inner)
    if b[:4] == b"%PDF":
        return "pdf", None
    return "unknown", None


def complete(b: bytes) -> bool:
    """False for a truncated gzip stream; other payloads (PDF, plain text) are accepted as-is."""
    if b[:2] != b"\x1f\x8b":
        return len(b) > 0
    try:
        gzip.decompress(b)
        return True
    except (EOFError, OSError, zlib.error):
        return False


def convert_one(arxiv_id, path_str):
    """Runs in a worker process: extract .tex files only, convert, clean up. Returns (status, doc|None, n_words)."""
    latex = _latex()
    stem = arxiv_id.replace("/", "_")
    dest = TMP / stem
    try:
        kind, inner = sniff(Path(path_str).read_bytes())
        if kind in ("pdf", "unknown", "bad_gzip"):
            return f"no_latex_{kind}", None, 0
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        if kind == "tex":
            (dest / "main.tex").write_bytes(inner)
        else:
            with tarfile.open(fileobj=io.BytesIO(inner)) as t:
                members = [m for m in t.getmembers() if m.isfile() and m.name.lower().endswith(".tex")]
                t.extractall(dest, members=members, filter="data")
        main = latex.find_main(dest)
        if main is None:
            return "no_main_tex", None, 0
        doc = latex.convert(main)
        nw = sum(len(p.split()) for s in doc["full_text"] for p in s["paragraphs"])
        if nw < 1000 or len(doc["full_text"]) < 3:
            return "too_short", None, nw
        return "ok", doc, nw
    except Exception as e:
        return f"error_{type(e).__name__}", None, 0
    finally:
        shutil.rmtree(dest, ignore_errors=True)


def fetch(target, workers):
    SRC.mkdir(parents=True, exist_ok=True); TMP.mkdir(parents=True, exist_ok=True)
    cands = [json.loads(l) for l in CAND.open(encoding="utf-8")]
    done, n_ok = {}, 0
    if STATUS.exists():
        for r in csv.DictReader(STATUS.open(encoding="utf-8")):
            done[r["arxiv_id"]] = r["status"]
        n_ok = sum(s == "ok" for s in done.values())
    log(f"resume: {len(done)} processed, {n_ok} ok, target {target}")
    new_status = not STATUS.exists()
    sf = STATUS.open("a", newline="", encoding="utf-8")
    sw = csv.DictWriter(sf, fieldnames=["arxiv_id", "status", "n_words", "cited_by_count"])
    if new_status:
        sw.writeheader()
    out = OUT.open("a", encoding="utf-8")
    by_id = {c["arxiv_id"]: c for c in cands}
    last, pending, backoff = 0.0, [], 0

    def drain(block=False):
        nonlocal n_ok
        keep = []
        for aid, fut in pending:
            if block or fut.done():
                st, doc, nw = fut.result()
                c = by_id[aid]
                if st == "ok":
                    n_ok += 1
                    if not doc["abstract"]:
                        doc["abstract"] = c["abstract"]
                    out.write(json.dumps({"arxiv_id": aid, "openalex_id": c["openalex_id"], "year": c["year"],
                                          "cited_by_count": c["cited_by_count"], "subfield": c["subfield"],
                                          "topic": c["topic"], "venue": c["venue"], "authors": c["authors"],
                                          **doc, "title": doc["title"] or c["title"]}, ensure_ascii=False) + "\n")
                sw.writerow({"arxiv_id": aid, "status": st, "n_words": nw, "cited_by_count": c["cited_by_count"]})
            else:
                keep.append((aid, fut))
        pending[:] = keep
        out.flush(); sf.flush()

    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, c in enumerate(cands):
            if n_ok + len(pending) >= target and not pending:
                break
            if n_ok >= target:
                break
            aid = c["arxiv_id"]
            if aid in done:
                continue
            stem = aid.replace("/", "_")
            path = SRC / f"{stem}.src"
            if path.exists() and not complete(path.read_bytes()):
                path.unlink()  # truncated leftover from an earlier run
            if not path.exists():
                # export.arxiv.org truncates large files at round MiB sizes, so use arxiv.org/src
                # (same >= 3 s spacing). Retry truncated / broken transfers in place.
                body, fail = None, ""
                for attempt in range(3):
                    wait = MIN_INTERVAL - (time.time() - last)
                    if wait > 0:
                        time.sleep(wait)
                    last = time.time()
                    try:
                        r = requests.get(f"https://arxiv.org/src/{aid}", headers=UA, timeout=180)
                    except requests.RequestException as e:
                        fail = f"net_{type(e).__name__}"; time.sleep(10 * (attempt + 1)); continue
                    if r.status_code in (429, 503):
                        backoff += 1
                        pause = int(r.headers.get("Retry-After", 60 * backoff))
                        log(f"arXiv {r.status_code} on {aid}; pausing {pause} s"); time.sleep(pause)
                        fail = f"http_{r.status_code}"; continue
                    if r.status_code == 403:
                        log("arXiv returned 403 (blocked); stopping. Re-run later.")
                        drain(block=True); out.close(); sf.close(); return
                    if r.status_code != 200:
                        fail = f"http_{r.status_code}"; break
                    if not complete(r.content):
                        fail = "truncated"; continue
                    body = r.content; backoff = 0; break
                if backoff > 5:
                    log("too many throttling responses; stopping (re-run later to resume)"); break
                if body is None:
                    log(f"download failed for {aid}: {fail}")
                    sw.writerow({"arxiv_id": aid, "status": f"download_{fail}", "n_words": 0, "cited_by_count": c["cited_by_count"]})
                    continue
                path.write_bytes(body)
            pending.append((aid, pool.submit(convert_one, aid, str(path))))
            drain()
            if (i + 1) % 100 == 0:
                log(f"scanned {i + 1} candidates | ok {n_ok} | in flight {len(pending)} | cited>={c['cited_by_count']}")
        drain(block=True)
    out.close(); sf.close()
    log(f"finished: ok={n_ok} (target {target})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("candidates"); a.add_argument("--n", type=int, default=14000)
    b = sub.add_parser("fetch"); b.add_argument("--target", type=int, default=10000); b.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    candidates(args.n) if args.cmd == "candidates" else fetch(args.target, args.workers)
