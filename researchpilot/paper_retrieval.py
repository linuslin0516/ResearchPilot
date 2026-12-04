"""Traditional and abstract-first retrieval over one fixed full-text corpus."""
import json
import math
from functools import cached_property
from pathlib import Path
from time import perf_counter

from researchpilot.rag import ROOT, make_evidence, prioritize_distinct_papers

K1 = 20
K2 = 5
PASSAGE_LIMIT = 24
FULLTEXT_DEPTHS = (100, 200, 400)
ABSTRACT_THRESHOLD = 0.55  # Provisional; calibrate on the fixed corpus before evaluating.
RERANKER_MODEL = "BAAI/bge-reranker-base"
RERANKER_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"


class PaperRetriever:
    def __init__(self, index_root=ROOT / "data/vectordb", k1=K1, k2=K2,
                 abstract_threshold=ABSTRACT_THRESHOLD):
        from researchpilot.fulltext import FullTextStore
        from sentence_transformers import SentenceTransformer

        if not 1 <= k2 <= k1 <= FULLTEXT_DEPTHS[-1]:
            raise ValueError("Expected 1 <= K2 <= K1 <= 400.")
        if not math.isfinite(abstract_threshold) or not -1 <= abstract_threshold <= 1:
            raise ValueError("Abstract similarity threshold must be between -1 and 1.")
        self.root = Path(index_root)
        self.k1 = k1
        self.k2 = k2
        self.threshold = abstract_threshold
        directory = self.root / "arxiv_fulltext"
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        embedder = SentenceTransformer(config["model"], device="cpu")
        embedder.max_seq_length = config.get("max_seq_length", 512)
        self.fulltext = FullTextStore(directory, model=embedder)
        if self.fulltext.index.ntotal != len(self.fulltext.meta):
            raise ValueError("Full-text index and metadata have different row counts.")

    @cached_property
    def abstract_index(self):
        import faiss
        import numpy as np
        import pandas as pd

        directory = self.root / "anthology_abstracts"
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        if config["model"] != self.fulltext.cfg["model"] or config.get(
                "max_seq_length", 512) != self.fulltext.cfg.get("max_seq_length", 512):
            raise ValueError("Abstract and full-text indexes must use compatible embedding settings.")
        metadata = pd.read_parquet(directory / "meta.parquet").reset_index(drop=True)
        index = faiss.read_index(str(directory / "index.faiss"))
        if index.ntotal != len(metadata):
            raise ValueError("Abstract index and metadata have different row counts.")
        eligible = metadata["anthology_id"].isin(self.fulltext.meta["anthology_id"])
        eligible &= metadata["abstract"].fillna("").str.strip().ne("")
        rows = metadata.loc[eligible].drop_duplicates("anthology_id").index.to_numpy(dtype=np.int64)
        ids = metadata["anthology_id"].iloc[rows].tolist()
        scoped = faiss.IndexFlatIP(index.d)
        if len(rows):
            scoped.add(index.reconstruct_batch(rows))
        return scoped, ids, config["query_prefix"]

    @cached_property
    def reranker(self):
        from sentence_transformers import CrossEncoder

        return CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, max_length=512, device="cpu")

    def abstract_candidates(self, question, fulltext_vector):
        index, ids, prefix = self.abstract_index
        if not ids:
            return []
        vector = fulltext_vector[None]
        if prefix != self.fulltext.cfg["query_prefix"]:
            vector = self.fulltext.model.encode([prefix + question], normalize_embeddings=True).astype("float32")
        scores, rows = index.search(vector, min(self.k1, len(ids)))
        return [ids[row] for score, row in zip(scores[0], rows[0])
                if row >= 0 and score >= self.threshold]

    def fulltext_candidates(self, vector, excluded, limit):
        papers = {}
        for depth in FULLTEXT_DEPTHS:
            hits = self.fulltext.search_vector(vector, k=depth)
            for hit in hits:
                paper_id = hit["anthology_id"]
                if (paper_id not in excluded and isinstance(hit["text"], str)
                        and hit["text"].strip()):
                    papers.setdefault(paper_id, None)
                    if len(papers) == limit:
                        return list(papers)
            if len(hits) < depth:
                break
        return list(papers)

    def retrieve(self, question, mode, paper_id=None, compare=False):
        if mode not in ("traditional", "adaptive"):
            raise ValueError(f"Unknown comparison mode: {mode}")
        start = perf_counter()
        vector = self.fulltext.encode_query(question)
        query_finished = perf_counter()
        initial = self.abstract_candidates(question, vector) if mode == "adaptive" and not paper_id else []
        abstract_finished = perf_counter()
        fallback = not paper_id and len(initial) < self.k1
        added = self.fulltext_candidates(vector, set(initial), self.k1 - len(initial)) if fallback else []
        recall_finished = perf_counter()

        if paper_id:
            candidates = [paper_id] if self.fulltext.has(paper_id) else []
            retained = candidates
        else:
            candidates = initial + added
            representatives = self.fulltext.search_vector(
                vector, candidates, len(candidates), one_per_paper=True
            ) if candidates else []
            if representatives:
                scores = self.reranker.predict([
                    (question, f"{hit['title']}\n{hit['text']}") for hit in representatives
                ])
                ranked = sorted(zip(scores, representatives), key=lambda item: -float(item[0]))
                retained = [hit["anthology_id"] for _, hit in ranked[:self.k2]]
            else:
                retained = []
        rerank_finished = perf_counter()

        hits = self.fulltext.search_vector(vector, retained, PASSAGE_LIMIT) if retained else []
        hits = [hit for hit in hits if isinstance(hit["text"], str) and hit["text"].strip()]
        if compare:
            hits = prioritize_distinct_papers(hits)

        trace = {
            "mode": mode, "k1": self.k1, "k2": self.k2,
            "abstract_threshold": self.threshold if mode == "adaptive" else None,
            "abstract_candidates": initial, "fulltext_candidates": added,
            "searched_fulltext_corpus": fallback,
            "candidates": candidates, "retained_papers": retained,
            "timing_seconds": {
                "query_embedding": query_finished - start,
                "abstract": abstract_finished - query_finished,
                "fulltext_recall": recall_finished - abstract_finished,
                "within_paper_and_rerank": rerank_finished - recall_finished,
                "final_passages": perf_counter() - rerank_finished,
            },
        }
        return [make_evidence(hit, hit["section"] or "Full text", hit["text"]) for hit in hits], trace
