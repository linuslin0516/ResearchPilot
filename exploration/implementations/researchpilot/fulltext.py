"""On-demand full text (proposal level 2): load a paper's full text only when the agent selects it.

    store = FullTextStore()                        # opens data/vectordb/arxiv_fulltext
    status = store.ensure("2020.acl-main.703")     # fetch -> convert -> chunk -> embed -> append, once
    hits = store.search("What noising functions do they try?", anthology_ids=["2020.acl-main.703"], k=5)

Pipeline per paper (same code as the offline scripts, so chunks are identical):
  Semantic Scholar ACL:<id> -> arXiv ID -> arxiv.org/e-print -> extract (no execution) -> LaTeX->JSON
  -> section-192-hdremb chunks -> BGE embeddings -> append to FAISS + meta.parquet (persisted).
Negative results (no arXiv / no LaTeX / conversion failed) are cached in status.json so we never retry them
in a loop. arXiv requests are spaced >= 3 s apart (process-wide).
"""
from __future__ import annotations

import difflib, functools, importlib.util, json, os, re, threading, time
import xml.etree.ElementTree as ET
from pathlib import Path

import faiss, numpy as np, pandas as pd, requests

ROOT = Path(__file__).resolve().parents[3]
INDEX_DIR = ROOT / "data/vectordb/arxiv_fulltext"
SRC_DIR = ROOT / "data/raw/arxiv_src"
EXT_DIR = ROOT / "data/raw/arxiv_extracted"
UA = {"User-Agent": "researchpilot-course-project/0.1 (academic, non-commercial)"}
ARXIV_MIN_INTERVAL = 3.0


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "exploration/data_pipeline/scripts" / file)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


@functools.lru_cache(maxsize=1)
def _anthology_titles():
    df = pd.read_json(ROOT / "data/processed/anthology_papers.jsonl", lines=True)
    return dict(zip(df["anthology_id"], df["title"]))


def _norm_title(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


chunking = _load("rp_chunking", "03_chunking_experiment.py")
latex = _load("rp_latex", "07_latex_to_json.py")
fetch = _load("rp_fetch", "06_fetch_arxiv_source.py")


class FullTextStore:
    def __init__(self, index_dir: Path = INDEX_DIR, model=None, *, paper_key="anthology_id"):
        self.dir = Path(index_dir)
        self.cfg = json.loads((self.dir / "config.json").read_text())
        self.index = faiss.read_index(str(self.dir / "index.faiss"))
        self.paper_key = paper_key
        self.hit_columns = [paper_key, "chunk_id", "title", "section", "kind", "text"]
        if paper_key == "anthology_id":
            self.hit_columns.append("arxiv_id")
        import pyarrow.parquet as pq
        if "spans" in pq.read_schema(self.dir / "meta.parquet").names:
            self.hit_columns.append("spans")
        columns = self.hit_columns if paper_key == "paper_id" else None
        self.meta = pd.read_parquet(self.dir / "meta.parquet", columns=columns)
        self.status_path = self.dir / "status.json"
        self.status = {}
        if paper_key == "anthology_id" and self.status_path.exists():
            self.status = json.loads(self.status_path.read_text())
        for aid in self.meta[paper_key].unique():
            self.status.setdefault(aid, "ok")
        self._model = model
        self._lock = threading.Lock()
        self._last_arxiv = 0.0

    # ------------------------------------------------------------------ public
    @property
    def model(self):
        if self._model is None:
            import torch
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.cfg["model"], device="cuda" if torch.cuda.is_available() else "cpu")
            self._model.max_seq_length = self.cfg.get("max_seq_length", 512)
        return self._model

    def has(self, anthology_id: str) -> bool:
        return self.status.get(anthology_id) == "ok"

    def ensure(self, anthology_id: str) -> str:
        """Make sure the paper's full text is indexed. Returns 'ok' or a reason it is unavailable."""
        if anthology_id in self.status:
            return self.status[anthology_id]
        if self.paper_key != "anthology_id":
            return "outside_fixed_corpus"
        with self._lock:
            if anthology_id in self.status:
                return self.status[anthology_id]
            try:
                st = self._ingest(anthology_id)
            except requests.RequestException as e:   # transient: do not cache, allow a later retry
                return f"network_error:{type(e).__name__}"
            self.status[anthology_id] = st
            self.status_path.write_text(json.dumps(self.status, indent=0))
            return st

    def encode_query(self, query: str):
        return self.model.encode(
            [self.cfg["query_prefix"] + query], normalize_embeddings=True
        ).astype(np.float32)[0]

    def search(self, query: str, anthology_ids: list[str] | None = None, k: int = 5):
        return self.search_vector(self.encode_query(query), anthology_ids, k)

    def search_vector(self, vector, anthology_ids=None, k=5, one_per_paper=False):
        if k <= 0:
            return []
        if anthology_ids:
            rows = np.flatnonzero(self.meta[self.paper_key].isin(anthology_ids))
            if not len(rows):
                return []
            scores = self.index.reconstruct_batch(rows) @ vector
            order = np.argsort(-scores, kind="stable")
            pairs = ((float(scores[i]), int(rows[i])) for i in order)
        else:
            scores, rows = self.index.search(vector[None], k)
            pairs = ((float(score), int(row)) for score, row in zip(scores[0], rows[0]) if row >= 0)

        hits, seen = [], set()
        for score, row in pairs:
            record = self.meta.iloc[row][self.hit_columns].to_dict()
            if one_per_paper:
                paper_id = record[self.paper_key]
                if paper_id in seen or not isinstance(record["text"], str) or not record["text"].strip():
                    continue
                seen.add(paper_id)
            hits.append({"score": score, **record})
            if len(hits) == k:
                break
        return hits

    # ------------------------------------------------------------------ internals
    def _arxiv_id(self, anthology_id):
        """Semantic Scholar first (set S2_API_KEY for a private quota); if it is rate-limited or has
        no arXiv link, fall back to an exact-title search on the arXiv API."""
        headers = {**UA, **({"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {})}
        for attempt in range(2):
            r = requests.get(f"https://api.semanticscholar.org/graph/v1/paper/ACL:{anthology_id}",
                             params={"fields": "externalIds"}, headers=headers, timeout=30)
            if r.status_code != 429:
                break
            time.sleep(3)
        if r.status_code == 200:
            aid = (r.json().get("externalIds") or {}).get("ArXiv")
            if aid:
                return aid
        elif r.status_code not in (404, 429):
            r.raise_for_status()
        return self._arxiv_by_title(anthology_id)

    def _arxiv_by_title(self, anthology_id):
        title = _anthology_titles().get(anthology_id)
        if not title:
            return None
        self._throttle()
        try:
            r = requests.get("http://export.arxiv.org/api/query", headers=UA, timeout=30,
                             params={"search_query": f'ti:"{re.sub(r"[^A-Za-z0-9 ]", " ", title)}"', "max_results": 5})
        finally:
            self._last_arxiv = time.time()
        r.raise_for_status()
        ns = {"a": "http://www.w3.org/2005/Atom"}
        want = _norm_title(title)
        for e in ET.fromstring(r.text).findall("a:entry", ns):
            got = _norm_title(e.findtext("a:title", "", ns))
            if got and difflib.SequenceMatcher(None, want, got).ratio() >= 0.95:
                return re.sub(r"v\d+$", "", e.findtext("a:id", "", ns).rsplit("/abs/", 1)[-1])
        return None

    def _throttle(self):
        wait = ARXIV_MIN_INTERVAL - (time.time() - self._last_arxiv)
        if wait > 0:
            time.sleep(wait)

    def _download(self, arxiv_id):
        self._throttle()
        SRC_DIR.mkdir(parents=True, exist_ok=True)
        try:
            return fetch.download(arxiv_id)
        finally:
            self._last_arxiv = time.time()

    def _ingest(self, anthology_id):
        arxiv_id = self._arxiv_id(anthology_id)
        if not arxiv_id:
            return "no_arxiv"
        st = self._download(arxiv_id)
        if not st.startswith(("ok", "cached")):
            return f"download_{st}"
        stem = arxiv_id.replace("/", "_")
        src = next(SRC_DIR.glob(stem + ".*"))
        if not latex.extract(src, EXT_DIR / stem):
            return "no_latex"
        main = latex.find_main(EXT_DIR / stem)
        if main is None:
            return "no_main_tex"
        doc = latex.convert(main)
        nw = sum(len(p.split()) for s in doc["full_text"] for p in s["paragraphs"])
        if nw < 1000 or len(doc["full_text"]) < 3:
            return "too_short"
        self._add(anthology_id, stem, doc)
        return "ok"

    def _add(self, anthology_id, arxiv_id, doc):
        text, units = chunking.build_doc(doc)
        fn = chunking.STRATEGIES[self.cfg["chunk_strategy"]]
        starts = {u["start"]: u for u in units}
        rows = []
        for ci, c in enumerate(fn(self.model.tokenizer, doc["title"], text, units)):
            u0 = starts.get(c["spans"][0][0])
            rows.append({"arxiv_id": arxiv_id, "anthology_id": anthology_id, "chunk_id": f"{arxiv_id}#{ci}",
                         "title": doc["title"], "section": u0["section"] if u0 else "",
                         "kind": u0["kind"] if u0 else "para", "spans": json.dumps(c["spans"]),
                         "header": c["header"], "text": "\n".join(text[s:e] for s, e in c["spans"])})
        df = pd.DataFrame(rows)
        emb = self.model.encode((df["header"] + df["text"]).tolist(), batch_size=64,
                                normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)
        self.index.add(emb)
        self.meta = pd.concat([self.meta, df[self.meta.columns]], ignore_index=True)
        faiss.write_index(self.index, str(self.dir / "index.faiss"))
        self.meta.to_parquet(self.dir / "meta.parquet", index=False)
        cfg = {**self.cfg, "n_vectors": int(self.index.ntotal)}
        (self.dir / "config.json").write_text(json.dumps(cfg, indent=2))


if __name__ == "__main__":
    import sys
    store = FullTextStore()
    for aid in sys.argv[1:] or ["2020.acl-main.703"]:
        t0 = time.time()
        st = store.ensure(aid)
        print(f"{aid}: {st} ({time.time() - t0:.1f}s) vectors={store.index.ntotal}")
        if st == "ok":
            for h in store.search("What pre-training objectives or noising functions are compared?", [aid], k=2):
                print(f"  {h['score']:.3f} [{h['section']}] {h['text'][:120]}")
