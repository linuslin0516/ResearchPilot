"""Two-level (hierarchical) retrieval over the full-text corpus.

    level 1  papers_abstracts : title + abstract, one vector per paper   -> top `n_papers` papers
    level 2  papers_fulltext  : section-192 chunks of the SAME papers     -> top `k` chunks inside them

Every paper in papers_abstracts has full text in papers_fulltext (join key: paper_id).

    from researchpilot.hierarchical import HierarchicalIndex
    hx = HierarchicalIndex()
    papers = hx.search_papers("contrastive image-text pretraining", n=5)          # abstract-level answer
    chunks = hx.search("How is CLIP's zero-shot classifier built?", n_papers=5, k=8)  # drill into full text
    hx.search_papers("retrieval-augmented generation", n=10, min_year=2020, min_citations=100,
                     sort_by="cited_by_count")                                     # filter by date / impact

CLI: python -m researchpilot.hierarchical "your question"
"""
from __future__ import annotations

import json
from pathlib import Path

import faiss, numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
VDB = ROOT / "data/vectordb"


class HierarchicalIndex:
    def __init__(self, model=None):
        self.cfg = json.loads((VDB / "papers_abstracts/config.json").read_text())
        self.abs_index = faiss.read_index(str(VDB / "papers_abstracts/index.faiss"))
        self.abs_meta = pd.read_parquet(VDB / "papers_abstracts/meta.parquet")
        self.ft_index = faiss.read_index(str(VDB / "papers_fulltext/index.faiss"))
        self.ft_meta = pd.read_parquet(VDB / "papers_fulltext/meta.parquet",
                                       columns=["paper_id", "chunk_id", "section", "kind", "text"])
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

    PAPER_COLS = ["paper_id", "title", "authors", "publication_date", "year", "venue_short", "tags",
                  "cited_by_count", "anthology_url", "source"]

    def search_papers(self, query: str, n: int = 5, qv=None, *, min_year: int | None = None,
                      max_year: int | None = None, min_citations: int | None = None,
                      venues: list[str] | None = None, sort_by: str = "score") -> pd.DataFrame:
        """Level 1. Filters (publication year, citation count, venue_short such as "ACL"/"ICLR") are applied
        before taking the top n, so a filter never returns fewer than n papers when n match.
        sort_by: "score" (relevance, default), "cited_by_count" or "publication_date" -- re-orders the top n."""
        qv = self.embed(query) if qv is None else qv
        m = self.abs_meta
        mask = np.ones(len(m), dtype=bool)
        if min_year is not None:
            mask &= m["year"].fillna(0).to_numpy() >= min_year
        if max_year is not None:
            mask &= m["year"].fillna(9999).to_numpy() <= max_year
        if min_citations is not None:
            mask &= m["cited_by_count"].fillna(0).to_numpy() >= min_citations
        if venues:
            mask &= m["venue_short"].isin(venues).to_numpy()
        S, I = self.abs_index.search(qv, self.abs_index.ntotal)     # 10.7K vectors: exact, ~ms
        keep = mask[I[0]]
        S, I = S[0][keep][:n], I[0][keep][:n]
        out = m.iloc[I][self.PAPER_COLS + ["abstract"]].copy()
        out.insert(0, "score", S)
        if sort_by != "score":
            out = out.sort_values(sort_by, ascending=False)
        return out.reset_index(drop=True)

    def search(self, query: str, n_papers: int = 5, k: int = 8, **filters) -> pd.DataFrame:
        """Level 2: top-k chunks inside the level-1 papers. Each chunk row carries its paper's metadata
        (title, authors, publication_date, venue_short, tags, cited_by_count, anthology_url).
        `filters` are passed to search_papers (min_year, max_year, min_citations, venues)."""
        qv = self.embed(query)
        papers = self.search_papers(query, n_papers, qv, **filters)
        if papers.empty:
            return pd.DataFrame()
        rows = np.concatenate([self.rows_by_paper[p] for p in papers["paper_id"] if p in self.rows_by_paper])
        E = np.vstack([self.ft_index.reconstruct(int(i)) for i in rows])
        s = E @ qv[0]
        top = np.argsort(-s)[:k]
        out = self.ft_meta.iloc[rows[top]][["paper_id", "chunk_id", "section", "kind", "text"]].copy()
        out.insert(0, "score", s[top])
        out = out.merge(self.abs_meta[self.PAPER_COLS].drop(columns="source"), on="paper_id", how="left")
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
