"""Smoke-test a vector index.

python scripts/05_query.py anthology_abstracts "faithfulness evaluation in long-document summarization" -k 5
python scripts/05_query.py qasper_fulltext "What datasets do they use?" --paper 1909.00694
"""
import argparse, json
from pathlib import Path

import faiss, numpy as np, pandas as pd
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[3]

ap = argparse.ArgumentParser()
ap.add_argument("index"); ap.add_argument("query")
ap.add_argument("-k", type=int, default=5); ap.add_argument("--paper", default=None)
a = ap.parse_args()

d = ROOT / "data/vectordb" / a.index
cfg = json.loads((d / "config.json").read_text())
index, meta = faiss.read_index(str(d / "index.faiss")), pd.read_parquet(d / "meta.parquet")
model = SentenceTransformer(cfg["model"])
q = model.encode([cfg["query_prefix"] + a.query], normalize_embeddings=True).astype(np.float32)

if a.paper:  # restrict to one paper's chunks
    ids = np.where(meta["paper_id"] == a.paper)[0]
    sub = np.vstack([index.reconstruct(int(i)) for i in ids])
    s = sub @ q[0]; top = np.argsort(-s)[: a.k]
    hits = [(float(s[j]), int(ids[j])) for j in top]
else:
    S, I = index.search(q, a.k)
    hits = list(zip(S[0].tolist(), I[0].tolist()))
for score, i in hits:
    r = meta.iloc[i]
    head = r.get("anthology_id", r.get("chunk_id", r.get("corpusid", "")))
    body = r.get("abstract") if "abstract" in r and isinstance(r.get("abstract"), str) and r.get("abstract") else r.get("text", "")
    print(f"{score:.3f}  {head}  {r.get('title', '')[:70]}\n        {str(body)[:160]}")
