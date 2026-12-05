"""Read-only index access; no downloads, conversion or index mutations."""
from pathlib import Path
import json, threading
import faiss, numpy as np, pandas as pd

class FullTextStore:
    def __init__(self, index_dir: Path, model=None, *, paper_key="paper_id"):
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
