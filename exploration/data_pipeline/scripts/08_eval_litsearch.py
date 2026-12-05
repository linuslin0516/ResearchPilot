"""Dense-only baseline on LitSearch (title+abstract index): Recall@5/20 and nDCG@10, by query set."""
import json
from pathlib import Path

import faiss, numpy as np, pandas as pd
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[3]
d = ROOT / "data/vectordb/litsearch_corpus"
cfg = json.loads((d / "config.json").read_text())
index, meta = faiss.read_index(str(d / "index.faiss")), pd.read_parquet(d / "meta.parquet")
q = pd.read_json(ROOT / "data/raw/litsearch/query.jsonl", lines=True)
model = SentenceTransformer(cfg["model"], device="cuda")
E = model.encode([cfg["query_prefix"] + x for x in q["query"]], normalize_embeddings=True, batch_size=64).astype(np.float32)
_, I = index.search(E, 100)
ids = meta["corpusid"].to_numpy()

rows = []
for (_, r), top in zip(q.iterrows(), I):
    gold, ranked = set(r["corpusids"]), list(ids[top])
    rec = lambda k: len(gold & set(ranked[:k])) / len(gold)
    dcg = sum(1 / np.log2(i + 2) for i, c in enumerate(ranked[:10]) if c in gold)
    idcg = sum(1 / np.log2(i + 2) for i in range(min(10, len(gold))))
    rows.append({"set": r["query_set"], "spec": r["specificity"], "R@5": rec(5), "R@20": rec(20), "nDCG@10": dcg / idcg})
df = pd.DataFrame(rows)
print(df[["R@5", "R@20", "nDCG@10"]].mean().round(3).to_string())
print(df.groupby(["set"])[["R@5", "R@20", "nDCG@10"]].mean().round(3).to_string())
out = ROOT / "data/processed/litsearch_dense_baseline.json"
out.write_text(json.dumps({"overall": df[["R@5", "R@20", "nDCG@10"]].mean().round(4).to_dict(),
                           "by_set": df.groupby("set")[["R@5", "R@20", "nDCG@10"]].mean().round(4).to_dict()}, indent=2))
