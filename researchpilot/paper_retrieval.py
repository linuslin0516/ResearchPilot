"""Traditional and abstract-first retrieval over one fixed full-text corpus."""
import json
import math
import re
from functools import cached_property
from pathlib import Path
from time import perf_counter

from researchpilot.rag import ROOT, make_evidence, prioritize_distinct_papers

K1 = 20
K2 = 5
PASSAGE_LIMIT = 24
FULLTEXT_DEPTHS = (100, 200, 400)
PAPER_MODES = ("traditional", "adaptive", "adaptive-hybrid")
HYBRID_DEPTH = 100
KEYWORD = re.compile(r"[\w]+(?:[-.][\w]+)*")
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
        abstracts = metadata.iloc[rows]
        texts = (abstracts["title"].fillna("") + " " + abstracts["abstract"]).tolist()
        return scoped, ids, config["query_prefix"], texts

    @cached_property
    def keyword_index(self):
        from rank_bm25 import BM25Okapi
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

        documents = [KEYWORD.findall(text.casefold()) for text in self.abstract_index[3]]
        return (BM25Okapi(documents) if any(documents) else None), ENGLISH_STOP_WORDS

    @cached_property
    def reranker(self):
        from sentence_transformers import CrossEncoder

        return CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, max_length=512, device="cpu")

    def abstract_candidates(self, question, fulltext_vector, hybrid=False):
        index, ids, prefix, _ = self.abstract_index
        if not ids:
            return [], [], []
        vector = fulltext_vector[None]
        if prefix != self.fulltext.cfg["query_prefix"]:
            vector = self.fulltext.model.encode([prefix + question], normalize_embeddings=True).astype("float32")
        depth = max(self.k1, HYBRID_DEPTH) if hybrid else self.k1
        scores, rows = index.search(vector, min(depth, len(ids)))
        dense = [ids[row] for score, row in zip(scores[0], rows[0])
                 if row >= 0 and score >= self.threshold]
        if not hybrid:
            return dense, dense, []

        import numpy as np
        from researchpilot.fulltext import chunking

        bm25, stop_words = self.keyword_index
        terms = list(dict.fromkeys(
            term for term in KEYWORD.findall(question.casefold()) if term not in stop_words
        ))
        keyword = []
        if bm25 is not None and terms:
            scores = bm25.get_scores(terms)
            keyword = [ids[row] for row in np.argsort(-scores, kind="stable")[:depth]
                       if scores[row] > 0]
        fused = chunking.rrf(dense, keyword, k=60)
        return fused[:self.k1], dense, keyword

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
        if mode not in PAPER_MODES:
            raise ValueError(f"Unknown comparison mode: {mode}")
        start = perf_counter()
        vector = self.fulltext.encode_query(question)
        query_finished = perf_counter()
        uses_abstracts = mode != "traditional"
        initial, dense, keyword = self.abstract_candidates(
            question, vector, hybrid=mode == "adaptive-hybrid"
        ) if uses_abstracts and not paper_id else ([], [], [])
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
            "abstract_threshold": self.threshold if uses_abstracts else None,
            "abstract_dense_candidates": dense, "abstract_keyword_candidates": keyword,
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
