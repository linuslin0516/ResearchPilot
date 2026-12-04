"""Two-level (hierarchical) retrieval over the full-text corpus.

    level 1  papers_abstracts : title + abstract, one vector per paper   -> top `n_papers` papers
    level 2  papers_fulltext  : section-192 chunks of the SAME papers     -> top `k` chunks inside them

Every paper in papers_abstracts has full text in papers_fulltext (join key: paper_id).

    from researchpilot.hierarchical import HierarchicalIndex
    hx = HierarchicalIndex()
    papers = hx.search_papers("contrastive image-text pretraining", n=5)          # abstract-level answer
    chunks = hx.search("How is CLIP's zero-shot classifier built?", n_papers=5, k=8)  # drill into full text

CLI: python -m researchpilot.hierarchical "your question"
"""
from __future__ import annotations

import json
from pathlib import Path

import faiss, numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
VDB = ROOT / "data/vectordb"


class HierarchicalIndex:
    def __init__(self, model=None):
        self.cfg = json.loads((VDB / "papers_abstracts/config.json").read_text())
        self.abs_index = faiss.read_index(str(VDB / "papers_abstracts/index.faiss"))
        self.abs_meta = pd.read_parquet(VDB / "papers_abstracts/meta.parquet")
        self.ft_index = faiss.read_index(str(VDB / "papers_fulltext/index.faiss"))
        self.ft_meta = pd.read_parquet(VDB / "papers_fulltext/meta.parquet",
                                       columns=["paper_id", "source", "chunk_id", "title", "section", "kind", "text"])
        # chunk rows per paper, for restricting level-2 search to the level-1 papers
        self.rows_by_paper = self.ft_meta.groupby("paper_id").indices
        self._model = model

    @property
    def model(self):
        if self._model is None:
            import torch
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.cfg["model"], device="cuda" if torch.cuda.is_available() else "cpu")
        return self._model

    def embed(self, q: str) -> np.ndarray:
        return self.model.encode([self.cfg["query_prefix"] + q], normalize_embeddings=True).astype(np.float32)

    def search_papers(self, query: str, n: int = 5, qv=None) -> pd.DataFrame:
        qv = self.embed(query) if qv is None else qv
        S, I = self.abs_index.search(qv, n)
        out = self.abs_meta.iloc[I[0]][["paper_id", "title", "year", "venue", "cited_by_count", "source", "abstract"]].copy()
        out.insert(0, "score", S[0])
        return out.reset_index(drop=True)

    def search(self, query: str, n_papers: int = 5, k: int = 8) -> pd.DataFrame:
        qv = self.embed(query)
        papers = self.search_papers(query, n_papers, qv)
        rows = np.concatenate([self.rows_by_paper[p] for p in papers["paper_id"] if p in self.rows_by_paper])
        E = np.vstack([self.ft_index.reconstruct(int(i)) for i in rows])
        s = E @ qv[0]
        top = np.argsort(-s)[:k]
        out = self.ft_meta.iloc[rows[top]][["paper_id", "chunk_id", "title", "section", "kind", "text"]].copy()
        out.insert(0, "score", s[top])
        return out.reset_index(drop=True)


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "How does CLIP perform zero-shot image classification?"
    hx = HierarchicalIndex()
    print("LEVEL 1 papers:")
    for _, r in hx.search_papers(q, 5).iterrows():
        print(f"  {r.score:.3f}  [{r.paper_id}] {r.title[:70]} ({r.year}, cited {r.cited_by_count})")
    print("LEVEL 2 chunks:")
    for _, r in hx.search(q, 5, 5).iterrows():
        print(f"  {r.score:.3f}  {r.chunk_id} [{r.section[:40]}] {r.text[:140]}")
