"""Compare chunking strategies on QASPER using gold evidence paragraphs.

Task: for each question, retrieve chunks from its own paper (single-paper QA setting).
Fair comparison across chunk sizes: fill a fixed *context token budget* (512 / 1024 / 2048 tokens)
with the top-ranked chunks, then measure how much of the gold evidence text is covered.

Metrics (averaged over questions that have evidence):
  cov@B   = mean fraction of gold-evidence characters covered by retrieved chunks within budget B
  full@B  = share of questions where EVERY evidence item is >=50% covered within budget B

Usage: python scripts/03_chunking_experiment.py --split dev [--model BAAI/bge-base-en-v1.5]
"""
import argparse, json, re, time
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
BUDGETS = (512, 1024, 2048)
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
WORD = re.compile(r"\w+")

def norm(s):
    return re.sub(r"\s+", " ", s).strip()

# ---------------------------------------------------------------- document model
def build_doc(paper):
    """Units = paragraphs (with section) + figure/table captions. Returns text, unit spans."""
    parts, units, pos = [], [], 0
    for section_id, sec in enumerate(paper["full_text"]):
        name = norm(sec["section_name"] or "")
        for p in sec["paragraphs"]:
            p = norm(p)
            if not p:
                continue
            units.append({"start": pos, "end": pos + len(p), "section": name, "section_id": section_id, "kind": "para", "text": p})
            parts.append(p); pos += len(p) + 2
    for ft in paper.get("figures_and_tables", []):
        c = norm(ft.get("caption", ""))
        if c:
            units.append({"start": pos, "end": pos + len(c), "section": "Figures and Tables", "kind": "caption", "text": c})
            parts.append(c); pos += len(c) + 2
    return "\n\n".join(parts), units

def gold_spans(evidence, units):
    spans = []
    for ev in evidence:
        e = norm(ev.replace("FLOAT SELECTED:", ""))
        hit = next((u for u in units if u["text"] == e), None)
        if hit is None:  # prefix match tolerates small parse differences
            hit = next((u for u in units if e[:80] and u["text"].startswith(e[:80])), None)
        if hit:
            spans.append((hit["start"], hit["end"]))
    return spans

# ---------------------------------------------------------------- chunkers
def ntok(tok, s):
    return len(tok(s, add_special_tokens=False)["input_ids"])

def window_spans(tok, text, base, size, overlap):
    """Token-window a text; return char spans (absolute, offset by base)."""
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    offs = enc["offset_mapping"]
    if not offs:
        return []
    out, step, i = [], max(1, size - overlap), 0
    while True:
        j = min(i + size, len(offs))
        out.append((base + offs[i][0], base + offs[j - 1][1]))
        if j >= len(offs):
            break
        i += step
    return out

def chunk_fixed(tok, title, text, units, size, overlap):
    paras = [u for u in units if u["kind"] == "para"]
    caps = [u for u in units if u["kind"] == "caption"]
    if paras:
        body_end = paras[-1]["end"]
        chunks = [{"spans": [s], "header": ""} for s in window_spans(tok, text[:body_end], 0, size, overlap)]
    else:
        chunks = []
    chunks += [{"spans": [(u["start"], u["end"])], "header": ""} for u in caps]
    return chunks

def chunk_paragraph(tok, title, text, units, header=True):
    return [{"spans": [(u["start"], u["end"])],
             "header": f"{title} | {u['section']}\n" if header else ""} for u in units]

def chunk_section(tok, title, text, units, size, overlap=0, header=True):
    """Pack consecutive paragraphs of the same section up to `size` tokens; never cross sections.
    Over-long paragraphs are token-windowed. `overlap`: carry the last paragraph into the next chunk."""
    chunks, cur, cur_tok, cur_sec = [], [], 0, None
    def flush():
        nonlocal cur, cur_tok
        if cur:
            chunks.append({"spans": [(u["start"], u["end"]) for u in cur],
                           "header": f"{title} | {cur_sec}\n" if header else ""})
        cur, cur_tok = [], 0
    for u in units:
        t = ntok(tok, u["text"])
        if u["section"] != cur_sec:
            flush(); cur_sec = u["section"]
        if u["kind"] == "caption":
            flush(); chunks.append({"spans": [(u["start"], u["end"])], "header": f"{title} | {u['section']}\n" if header else ""}); continue
        if t > size:
            flush()
            for s in window_spans(tok, u["text"], u["start"], size, size // 4):
                chunks.append({"spans": [s], "header": f"{title} | {cur_sec}\n" if header else ""})
            continue
        if cur_tok + t > size:
            last = cur[-1] if (overlap and cur) else None
            flush()
            if last is not None and ntok(tok, last["text"]) + t <= size:
                cur, cur_tok = [last], ntok(tok, last["text"])
        cur.append(u); cur_tok += t
    flush()
    return chunks

STRATEGIES = {
    "fixed-128/32":       lambda tk, ti, tx, us: chunk_fixed(tk, ti, tx, us, 128, 32),
    "fixed-256/64":       lambda tk, ti, tx, us: chunk_fixed(tk, ti, tx, us, 256, 64),
    "fixed-512/128":      lambda tk, ti, tx, us: chunk_fixed(tk, ti, tx, us, 500, 128),
    "paragraph":          lambda tk, ti, tx, us: chunk_paragraph(tk, ti, tx, us),
    "section-128":        lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 128),
    "section-256":        lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 256),
    "section-256+ovl":    lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 256, overlap=1),
    "section-256-nohdr":  lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 256, header=False),
    "section-384":        lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 384),
    "section-480":        lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 480),
    # round 2: header used for the embedding only; context budget counts body tokens
    "paragraph-nohdr":    lambda tk, ti, tx, us: chunk_paragraph(tk, ti, tx, us, header=False),
    "section-192-nohdr":  lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 192, header=False),
    "section-192-hdremb": lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 192),
    "section-256-hdremb": lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 256),
    "section-320-nohdr":  lambda tk, ti, tx, us: chunk_section(tk, ti, tx, us, 320, header=False),
}

# ---------------------------------------------------------------- scoring
def coverage(chosen, gspans):
    """chosen: list of chunk span-lists. returns (mean cov over evidence, all>=0.5)."""
    covs = []
    for gs, ge in gspans:
        iv = sorted((max(s, gs), min(e, ge)) for c in chosen for s, e in c if min(e, ge) > max(s, gs))
        tot, cur_s, cur_e = 0, None, None
        for s, e in iv:
            if cur_e is None or s > cur_e:
                if cur_e is not None: tot += cur_e - cur_s
                cur_s, cur_e = s, e
            else:
                cur_e = max(cur_e, e)
        if cur_e is not None: tot += cur_e - cur_s
        covs.append(tot / max(1, ge - gs))
    return float(np.mean(covs)), all(c >= 0.5 for c in covs)

def take_budget(order, ntoks, budget):
    out, used = [], 0
    for i in order:
        if used + ntoks[i] > budget:
            if not out:  # always allow the first chunk
                out.append(i)
            break
        out.append(i); used += ntoks[i]
    return out

def rrf(*rankings, k=60):
    sc = {}
    for r in rankings:
        for rank, i in enumerate(r):
            sc[i] = sc.get(i, 0) + 1 / (k + rank + 1)
    return sorted(sc, key=lambda i: -sc[i])

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test", "train"])
    ap.add_argument("--model", default="BAAI/bge-base-en-v1.5")
    ap.add_argument("--strategies", default=",".join(STRATEGIES))
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    data = json.load(open(ROOT / f"data/raw/qasper/qasper-{args.split}-v0.3.json", encoding="utf-8"))
    model = SentenceTransformer(args.model, device="cuda" if __import__("torch").cuda.is_available() else "cpu")
    tok = model.tokenizer
    model.max_seq_length = 512

    # questions with matchable evidence
    papers, questions, n_unmatched = {}, [], 0
    for pid, p in data.items():
        text, units = build_doc(p)
        papers[pid] = (p["title"], text, units)
        for qa in p["qas"]:
            evs = [e for a in qa["answers"] for e in a["answer"]["evidence"]] if False else qa["answers"][0]["answer"]["evidence"]
            if qa["answers"][0]["answer"]["unanswerable"] or not evs:
                continue
            gs = gold_spans(evs, units)
            if len(gs) < len(evs):
                n_unmatched += 1
            if gs:
                questions.append((pid, qa["question"], gs))
    print(f"split={args.split} papers={len(papers)} questions_with_evidence={len(questions)} partially_unmatched={n_unmatched} model={args.model}")

    qemb = model.encode([QUERY_PREFIX + q for _, q, _ in questions], batch_size=128, normalize_embeddings=True, convert_to_numpy=True)

    results = {}
    for name in args.strategies.split(","):
        t0 = time.time()
        fn = STRATEGIES[name]
        per_paper = {}
        all_texts, owners = [], []
        for pid, (title, text, units) in papers.items():
            chs = fn(tok, title, text, units)
            for c in chs:
                c["text"] = c["header"] + "\n".join(text[s:e] for s, e in c["spans"])
            per_paper[pid] = chs
            all_texts += [c["text"] for c in chs]; owners += [pid] * len(chs)
        emb = model.encode(all_texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True)
        budget_texts = all_texts
        if name.endswith("-hdremb"):  # header only steers the embedding; LLM context gets body text
            budget_texts = [c["text"][len(c["header"]):] for chs in per_paper.values() for c in chs]
        ntoks_all = [len(x) for x in tok(budget_texts, add_special_tokens=False)["input_ids"]]
        idx, i0 = {}, 0
        for pid, chs in per_paper.items():
            n = len(chs)
            idx[pid] = (emb[i0:i0 + n], ntoks_all[i0:i0 + n],
                        BM25Okapi([WORD.findall(c["text"].lower()) for c in chs]) if n else None)
            i0 += n

        agg = {m: {b: [[], []] for b in BUDGETS} for m in ("dense", "bm25", "hybrid")}
        for qi, (pid, q, gs) in enumerate(questions):
            E, nt, bm = idx[pid]
            chs = per_paper[pid]
            dense = list(np.argsort(-(E @ qemb[qi])))
            sparse = list(np.argsort(-bm.get_scores(WORD.findall(q.lower()))))
            for m, order in (("dense", dense), ("bm25", sparse), ("hybrid", rrf(dense, sparse))):
                for b in BUDGETS:
                    sel = take_budget(order, nt, b)
                    c, full = coverage([chs[i]["spans"] for i in sel], gs)
                    agg[m][b][0].append(c); agg[m][b][1].append(full)
        avg_tok = float(np.mean(ntoks_all))
        results[name] = {"n_chunks": len(all_texts), "avg_tokens": round(avg_tok, 1),
                         "max_tokens": int(max(ntoks_all)),
                         **{f"{m}_cov@{b}": round(float(np.mean(agg[m][b][0])), 4) for m in agg for b in BUDGETS},
                         **{f"{m}_full@{b}": round(float(np.mean(agg[m][b][1])), 4) for m in agg for b in BUDGETS}}
        r = results[name]
        print(f"{name:18s} chunks={r['n_chunks']:6d} avgtok={r['avg_tokens']:6.1f} "
              f"| dense cov@512/1024/2048={r['dense_cov@512']:.3f}/{r['dense_cov@1024']:.3f}/{r['dense_cov@2048']:.3f} "
              f"| hybrid={r['hybrid_cov@512']:.3f}/{r['hybrid_cov@1024']:.3f}/{r['hybrid_cov@2048']:.3f} "
              f"| bm25@1024={r['bm25_cov@1024']:.3f} ({time.time()-t0:.0f}s)", flush=True)

    out = ROOT / f"data/processed/chunking_results_{args.split}_{args.model.split('/')[-1]}{args.tag}.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("saved", out)

if __name__ == "__main__":
    main()
