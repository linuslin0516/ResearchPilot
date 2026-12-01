"""Build FAISS vector indexes (cosine / inner product on normalized BGE embeddings).

Indexes (each in data/vectordb/<name>/ with index.faiss + meta.parquet + config.json):
  anthology_abstracts : every ACL Anthology paper, "title. abstract" (title only if no abstract)  -> app corpus, level 1
  litsearch_corpus    : LitSearch corpus_clean, "title. abstract"                                 -> LitSearch eval
  qasper_fulltext     : QASPER full text (train+dev+test), chunked with --strategy                -> QASPER eval / level 2

Usage: python scripts/04_build_vectordb.py --only qasper_fulltext --strategy section-256-hdremb
"""
import argparse, importlib.util, json, time
from pathlib import Path

import faiss, numpy as np, pandas as pd, torch
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/vectordb"
spec = importlib.util.spec_from_file_location("chunking", ROOT / "scripts/03_chunking_experiment.py")
chunking = importlib.util.module_from_spec(spec); spec.loader.exec_module(chunking)


def save(name, emb, meta: pd.DataFrame, cfg):
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    index = faiss.IndexFlatIP(emb.shape[1])
    index.add(emb.astype(np.float32))
    faiss.write_index(index, str(d / "index.faiss"))
    meta.to_parquet(d / "meta.parquet", index=False)
    (d / "config.json").write_text(json.dumps({**cfg, "n_vectors": int(index.ntotal), "dim": int(emb.shape[1])}, indent=2))
    print(f"[{name}] vectors={index.ntotal} dim={emb.shape[1]} -> {d}", flush=True)


def encode(model, texts, bs):
    t0 = time.time()
    e = model.encode(texts, batch_size=bs, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    print(f"  encoded {len(texts)} texts in {time.time()-t0:.0f}s", flush=True)
    return e


def build_anthology(model, cfg):
    df = pd.read_json(ROOT / "data/processed/anthology_papers.jsonl", lines=True)
    df["has_abstract"] = df["abstract"].str.len() > 0
    texts = [f"{t}. {a}" if a else t for t, a in zip(df["title"], df["abstract"])]
    # sort by length so batches are uniform (much faster), then restore order
    order = np.argsort([len(t) for t in texts])
    emb = np.empty((len(texts), model.get_sentence_embedding_dimension()), dtype=np.float32)
    emb[order] = encode(model, [texts[i] for i in order], 256)
    meta = df[["anthology_id", "title", "authors", "year", "venue", "url", "doi", "has_abstract", "abstract"]]
    save("anthology_abstracts", emb, meta, {**cfg, "text": "title. abstract"})


def build_litsearch(model, cfg):
    df = pd.read_json(ROOT / "data/raw/litsearch/corpus_clean.jsonl", lines=True)
    texts = [f"{t}. {a or ''}".strip() for t, a in zip(df["title"], df["abstract"])]
    order = np.argsort([len(t) for t in texts])
    emb = np.empty((len(texts), model.get_sentence_embedding_dimension()), dtype=np.float32)
    emb[order] = encode(model, [texts[i] for i in order], 256)
    save("litsearch_corpus", emb, df[["corpusid", "title", "abstract"]], {**cfg, "text": "title. abstract"})


def iter_qasper():
    for split in ("train", "dev", "test"):
        data = json.load(open(ROOT / f"data/raw/qasper/qasper-{split}-v0.3.json", encoding="utf-8"))
        for pid, p in data.items():
            yield split, pid, p


def iter_arxiv():
    for line in open(ROOT / "data/processed/arxiv_fulltext.jsonl", encoding="utf-8"):
        p = json.loads(line)
        yield p["anthology_id"], p["arxiv_id"], p


def build_fulltext(model, cfg, strategy, name, source):
    fn = chunking.STRATEGIES[strategy]
    rows = []
    for split, pid, p in source():
            text, units = chunking.build_doc(p)
            starts = {u["start"]: u for u in units}
            for ci, c in enumerate(fn(model.tokenizer, p["title"], text, units)):
                body = "\n".join(text[s:e] for s, e in c["spans"])
                u0 = starts.get(c["spans"][0][0])
                rows.append({"paper_id": pid, "split": split, "chunk_id": f"{pid}#{ci}", "title": p["title"],
                             "section": u0["section"] if u0 else "", "kind": u0["kind"] if u0 else "para",
                             "spans": json.dumps(c["spans"]), "header": c["header"], "text": body})
    df = pd.DataFrame(rows)
    if name == "arxiv_fulltext":  # split column holds anthology_id there
        df = df.rename(columns={"split": "anthology_id", "paper_id": "arxiv_id"})
    emb = encode(model, (df["header"] + df["text"]).tolist(), 128)
    save(name, emb, df, {**cfg, "chunk_strategy": strategy, "embed_text": "header + body", "context_text": "body"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="BAAI/bge-base-en-v1.5")
    ap.add_argument("--strategy", default="section-192-hdremb")
    ap.add_argument("--only", default="anthology_abstracts,litsearch_corpus,qasper_fulltext,arxiv_fulltext")
    args = ap.parse_args()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(args.model, device=dev, model_kwargs={"torch_dtype": torch.float16} if dev == "cuda" else {})
    model.max_seq_length = 512
    cfg = {"model": args.model, "normalized": True, "metric": "inner_product",
           "query_prefix": chunking.QUERY_PREFIX, "max_seq_length": 512}
    for name in args.only.split(","):
        {"anthology_abstracts": lambda: build_anthology(model, cfg),
         "litsearch_corpus": lambda: build_litsearch(model, cfg),
         "qasper_fulltext": lambda: build_fulltext(model, cfg, args.strategy, "qasper_fulltext", iter_qasper),
         "arxiv_fulltext": lambda: build_fulltext(model, cfg, args.strategy, "arxiv_fulltext", iter_arxiv)}[name]()


if __name__ == "__main__":
    main()
