"""Hybrid paper recall plus legacy retrieval over one fixed full-text corpus."""
import json
import math
import re
from urllib.parse import quote
from functools import cached_property
from pathlib import Path
from time import perf_counter

from researchpilot.rag import ROOT, make_evidence, prioritize_distinct_papers

DATASETS = {
    "data-v1": ("anthology_abstracts", "arxiv_fulltext", "anthology_id"),
    "data-v2": ("papers_abstracts", "papers_fulltext", "paper_id"),
}
K1 = 20
K2 = 5
PASSAGE_LIMIT = 24
FULLTEXT_DEPTHS = (100, 200, 400)
PAPER_MODES = ("traditional-48-focused","traditional-48", "traditional", "adaptive-v2", "traditional-v1", "adaptive", "adaptive-hybrid")
HYBRID_DEPTH = 100
KEYWORD = re.compile(r"[\w]+(?:[-.][\w]+)*")
ABSTRACT_THRESHOLD = 0.55  # Provisional; calibrate on the fixed corpus before evaluating.
RERANKER_MODEL = "BAAI/bge-reranker-base"
RERANKER_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"


class PaperRetriever:
    def __init__(self, index_root=ROOT / "data/vectordb", k1=K1, k2=K2,
                 abstract_threshold=ABSTRACT_THRESHOLD, *, dataset="data-v1", abstract_dense=False,
                 fulltext_directory=None):
        from researchpilot.fulltext import FullTextStore
        from sentence_transformers import SentenceTransformer

        if not 1 <= k2 <= k1 <= FULLTEXT_DEPTHS[-1]:
            raise ValueError("Expected 1 <= K2 <= K1 <= 400.")
        if not math.isfinite(abstract_threshold) or not -1 <= abstract_threshold <= 1:
            raise ValueError("Abstract similarity threshold must be between -1 and 1.")
        self.dataset = dataset
        self.abstract_dir, fulltext_dir, self.paper_key = DATASETS[dataset]
        self.root = Path(index_root)
        self.k1 = k1
        self.k2 = k2
        self.threshold = abstract_threshold
        self.abstract_dense = abstract_dense
        directory = Path(fulltext_directory) if fulltext_directory else self.root / fulltext_dir
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        embedder = SentenceTransformer(config["model"], device="cpu")
        embedder.max_seq_length = config.get("max_seq_length", 512)
        self.fulltext = FullTextStore(directory, model=embedder, paper_key=self.paper_key)
        if self.fulltext.index.ntotal != len(self.fulltext.meta):
            raise ValueError("Full-text index and metadata have different row counts.")

    @cached_property
    def abstract_metadata(self):
        """Lexical retrieval needs text, not the abstract embedding index."""
        import pandas as pd

        metadata = pd.read_parquet(self.root / self.abstract_dir / "meta.parquet").reset_index(drop=True)
        eligible = metadata[self.paper_key].isin(self.fulltext.meta[self.paper_key])
        eligible &= (metadata["title"].fillna("") + metadata["abstract"].fillna("")).str.strip().ne("")
        selected = metadata.loc[eligible].drop_duplicates(self.paper_key)
        selected.attrs["index_row_count"] = len(metadata)
        return selected

    @cached_property
    def abstract_index(self):
        import faiss
        import numpy as np

        directory = self.root / self.abstract_dir
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        if config["model"] != self.fulltext.cfg["model"] or config.get(
                "max_seq_length", 512) != self.fulltext.cfg.get("max_seq_length", 512):
            raise ValueError("Abstract and full-text indexes must use compatible embedding settings.")
        metadata = self.abstract_metadata
        total_rows = metadata.attrs["index_row_count"]
        metadata = metadata.loc[metadata["abstract"].fillna("").str.strip().ne("")]
        index = faiss.read_index(str(directory / "index.faiss"))
        if index.ntotal != total_rows:
            raise ValueError("Abstract index and metadata have different row counts.")
        rows = metadata.index.to_numpy(dtype=np.int64)
        if len(rows) and max(rows) >= index.ntotal:
            raise ValueError("Abstract index and metadata row positions disagree.")
        ids = metadata[self.paper_key].tolist()
        scoped = faiss.IndexFlatIP(index.d)
        if len(rows):
            scoped.add(index.reconstruct_batch(rows))
        texts = (metadata["title"].fillna("") + " " + metadata["abstract"].fillna("")).tolist()
        return scoped, ids, config["query_prefix"], texts

    @cached_property
    def keyword_index(self):
        from rank_bm25 import BM25Okapi
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

        frame = self.abstract_metadata
        texts = (frame["title"].fillna("") + " " + frame["abstract"].fillna("")).tolist()
        documents = [KEYWORD.findall(text.casefold()) for text in texts]
        return (BM25Okapi(documents) if any(documents) else None), ENGLISH_STOP_WORDS

    def keyword_candidates(self, question, depth=40):
        import numpy as np

        bm25, stop_words = self.keyword_index
        terms = list(dict.fromkeys(term for term in KEYWORD.findall(question.casefold())
                                   if term not in stop_words))
        if bm25 is None or not terms:
            return []
        scores = bm25.get_scores(terms)
        ids = self.abstract_metadata[self.paper_key].tolist()
        return [ids[row] for row in np.argsort(-scores, kind="stable")[:depth] if scores[row] > 0]

    def resolve_named_papers(self, question):
        """Conservative corpus-only acronym/title resolution, never evaluation IDs.

        Ambiguous or unrecognized names remain unresolved. Prefix matching keeps
        'RocketQA: ... Dense Passage Retrieval' from becoming the original DPR.
        """
        mentions = list(dict.fromkeys(re.findall(r"\b[A-Z][A-Z0-9-]{1,9}\b", question)))[:4]
        resolved = []
        for name in mentions:
            matches = []
            for row in self.abstract_metadata.to_dict("records"):
                title = row.get("title") or ""
                words = re.findall(r"[A-Za-z0-9]+", title)
                initials = "".join(w[0].upper() for w in words[:len(name)])
                exact = bool(re.match(re.escape(name) + r"(?:\b|:)", title, re.IGNORECASE))
                if exact or initials == name:
                    matches.append((row[self.paper_key], title))
            titles = {title.casefold().strip() for _, title in matches}
            if len(titles) == 1:
                resolved.append({"mention": name, "title": matches[0][1],
                                 "paper_ids": [pid for pid, _ in matches]})
        return resolved

    def joint_candidates(self, question, vector):
        """Mandatory body dense + lexical retrieval; optional abstract dense, no quotas."""
        body = self.fulltext_candidates(vector, set(), max(40, self.k1))
        lexical = self.keyword_candidates(question, max(40, self.k1))
        dense = []
        if self.abstract_dense:
            index, ids, prefix, _ = self.abstract_index
            query = vector[None]
            if prefix != self.fulltext.cfg["query_prefix"]:
                query = self.fulltext.model.encode([prefix + question], normalize_embeddings=True).astype("float32")
            _, rows = index.search(query, min(max(40, self.k1), len(ids))) if ids else (None, [[]])
            dense = [ids[row] for row in rows[0] if row >= 0]
        rankings = [body, lexical] + ([dense] if self.abstract_dense else [])
        scores = {}
        for ranking in rankings:
            for rank, pid in enumerate(ranking, 1):
                scores[pid] = scores.get(pid, 0.0) + 1.0 / (60 + rank)
        fused = sorted(scores, key=lambda pid: (-scores[pid], pid))
        return fused[:self.k1], {"body_dense": body, "title_abstract_bm25": lexical,
                                 "abstract_dense": dense, "fusion": "equal-weight RRF k=60"}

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

        from researchpilot.fulltext import chunking

        keyword = self.keyword_candidates(question, depth)
        fused = chunking.rrf(dense, keyword, k=60)
        return fused[:self.k1], dense, keyword

    def fulltext_candidates(self, vector, excluded, limit):
        papers = {}
        for depth in FULLTEXT_DEPTHS:
            hits = self.fulltext.search_vector(vector, k=depth)
            for hit in hits:
                paper_id = hit[self.paper_key]
                if (paper_id not in excluded and isinstance(hit["text"], str)
                        and hit["text"].strip()):
                    papers.setdefault(paper_id, None)
                    if len(papers) == limit:
                        return list(papers)
            if len(hits) < depth:
                break
        return list(papers)

    def traditional_chunks(self, question, vector, limit=None):
        """Fuse chunk rankings; metadata routes nominate one chunk per paper."""
        limit = self.k1 if limit is None else limit
        depth = max(40, limit)
        body = self.fulltext.search_vector(vector, k=depth)
        paper_routes = {"title_abstract_bm25": self.keyword_candidates(question, depth)}
        if self.abstract_dense:
            index, ids, prefix, _ = self.abstract_index
            query = vector[None]
            if prefix != self.fulltext.cfg["query_prefix"]:
                query = self.fulltext.model.encode(
                    [prefix + question], normalize_embeddings=True).astype("float32")
            _, rows = index.search(query, min(depth, len(ids))) if ids else (None, [[]])
            paper_routes["abstract_dense"] = [ids[i] for i in rows[0] if i >= 0]
        rankings = {"body_dense": body}
        for route, papers in paper_routes.items():
            representatives = self.fulltext.search_vector(
                vector, papers, len(papers), one_per_paper=True) if papers else []
            by_paper = {h[self.paper_key]: h for h in representatives}
            rankings[route] = [by_paper[p] for p in papers if p in by_paper]
        scores, hits = {}, {}
        for ranking in rankings.values():
            seen = set()
            for hit in ranking:
                key = (hit[self.paper_key], hit["chunk_id"])
                if key in seen or not isinstance(hit["text"], str) or not hit["text"].strip():
                    continue
                seen.add(key)
                hits[key] = hit
                scores[key] = scores.get(key, 0.0) + 1 / (60 + len(seen))
        ordered = sorted(scores, key=lambda key: (-scores[key], key))[:limit]
        return [hits[k] for k in ordered], {
            "chunk_rankings": {name: [h["chunk_id"] for h in rank] for name, rank in rankings.items()},
            "paper_routes": paper_routes, "fusion": "chunk RRF k=60"}

    def retrieve_traditional48(self, question, vector, start, paper_id=None):
        """Rerank only the first-stage 48 chunks; never expand to their papers."""
        if paper_id:
            if self.dataset == "data-v2" and not self.fulltext.has(paper_id):
                paper_id = next((pid for pid, meta in self.paper_metadata.items()
                                 if meta.get("anthology_id") == paper_id and self.fulltext.has(pid)), paper_id)
            seeds = self.fulltext.search_vector(vector, [paper_id], 48) if self.fulltext.has(paper_id) else []
            routes = {"scope": "explicit paper dense"}
        else:
            seeds, routes = self.traditional_chunks(question, vector, limit=48)
        seeds = [h for h in seeds if isinstance(h["text"], str) and h["text"].strip()]
        recalled = perf_counter()
        scores = []
        for offset in range(0, len(seeds), 32):
            scores.extend(float(v) for v in self.reranker.predict([
                (question, f"{h['title']}\n{h.get('section') or ''}\n{h['text']}")
                for h in seeds[offset:offset + 32]], batch_size=32))
        ranked = sorted(zip(scores, seeds), key=lambda pair: (
            -pair[0], str(pair[1][self.paper_key]), str(pair[1]["chunk_id"])))[:24]
        papers = list(dict.fromkeys(h[self.paper_key] for h in seeds))
        return [self.evidence(h) for _, h in ranked], {
            "mode": "traditional-48", "dataset": self.dataset, "k1": 48, "k1_unit": "chunks",
            "k2": None, "passage_limit": 24, "paper_expansion": False,
            "paper_filter_applied": False, "abstract_dense_enabled": self.abstract_dense,
            "candidates": papers, "retained_papers": papers,
            "seed_chunk_ids": [h["chunk_id"] for h in seeds], "recall_routes": routes,
            "reranked_chunk_count": len(seeds), "final_chunk_ids": [h["chunk_id"] for _, h in ranked],
            "final_reranker_scores": [score for score, _ in ranked],
            "timing_seconds": {"recall": recalled - start, "chunk_rerank": perf_counter() - recalled}}

    def retrieve_traditional(self, question, vector, start, paper_id=None):
        seeds, routes = ([], {}) if paper_id else self.traditional_chunks(question, vector)
        if paper_id and self.dataset == "data-v2" and not self.fulltext.has(paper_id):
            paper_id = next((pid for pid, meta in self.paper_metadata.items()
                             if meta.get("anthology_id") == paper_id and self.fulltext.has(pid)), paper_id)
        papers = ([paper_id] if self.fulltext.has(paper_id) else []) if paper_id else list(
            dict.fromkeys(h[self.paper_key] for h in seeds))
        recalled = perf_counter()
        # Enumerate every chunk in the selected papers: no dense shortlist or K2 gate.
        frame = self.fulltext.meta
        hits = frame.loc[frame[self.paper_key].isin(papers)].to_dict("records")
        hits = [h for h in hits if isinstance(h["text"], str) and h["text"].strip()]
        scores = []
        for offset in range(0, len(hits), 32):
            batch = hits[offset:offset + 32]
            scores.extend(float(v) for v in self.reranker.predict(
                [(question, f"{h['title']}\n{h.get('section') or ''}\n{h['text']}") for h in batch],
                batch_size=32))
        ordered = sorted(zip(scores, hits), key=lambda pair: (
            -pair[0], str(pair[1][self.paper_key]), str(pair[1]["chunk_id"])))
        selected = ordered[:PASSAGE_LIMIT]
        trace = {"mode": "traditional", "dataset": self.dataset, "k1": self.k1,
                 "k1_unit": "chunks", "k2": None, "paper_filter_applied": False,
                 "abstract_dense_enabled": self.abstract_dense,
                 "seed_chunk_ids": [h["chunk_id"] for h in seeds],
                 "candidates": papers, "retained_papers": papers, "recall_routes": routes,
                 "searched_fulltext_corpus": not bool(paper_id),
                 "reranked_chunk_count": len(hits),
                 "final_chunk_ids": [h["chunk_id"] for _, h in selected],
                 "final_reranker_scores": [score for score, _ in selected],
                 "timing_seconds": {"recall": recalled - start,
                                    "all_chunk_rerank": perf_counter() - recalled}}
        return [self.evidence(h) for _, h in selected], trace

    @cached_property
    def focused_recall(self):
        from researchpilot.optimized48 import FocusedRecall
        return FocusedRecall(self)

    def retrieve(self, question, mode, paper_id=None, compare=False):
        if mode not in PAPER_MODES:
            raise ValueError(f"Unknown comparison mode: {mode}")
        if mode == "traditional-48-focused":
            return self.focused_recall.retrieve(question, paper_id)
        start = perf_counter()
        vector = self.fulltext.encode_query(question)
        if mode == "traditional-48":
            return self.retrieve_traditional48(question, vector, start, paper_id)
        if mode == "traditional":
            return self.retrieve_traditional(question, vector, start, paper_id)
        query_finished = perf_counter()
        if mode == "adaptive-v2":
            raise ValueError("adaptive-v2 requires AdaptivePipeline.run(), including generation and checks.")
        joint = mode == "traditional"
        uses_abstracts = mode in ("adaptive", "adaptive-hybrid")
        initial, dense, keyword = self.abstract_candidates(
            question, vector, hybrid=mode == "adaptive-hybrid"
        ) if uses_abstracts and not paper_id else ([], [], [])
        abstract_finished = perf_counter()
        routes = {}
        if joint and not paper_id:
            initial, routes = self.joint_candidates(question, vector)
            dense, keyword = routes["abstract_dense"], routes["title_abstract_bm25"]
        fallback = not joint and not paper_id and len(initial) < self.k1
        added = self.fulltext_candidates(vector, set(initial), self.k1 - len(initial)) if fallback else []
        recall_finished = perf_counter()

        if paper_id:
            if self.dataset == "data-v2" and not self.fulltext.has(paper_id):
                paper_id = next((pid for pid, meta in self.paper_metadata.items()
                                 if meta.get("anthology_id") == paper_id and self.fulltext.has(pid)), paper_id)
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
                retained = [hit[self.paper_key] for _, hit in ranked[:self.k2]]
            else:
                retained = []
        rerank_finished = perf_counter()

        hits = self.fulltext.search_vector(vector, retained, PASSAGE_LIMIT) if retained else []
        hits = [hit for hit in hits if isinstance(hit["text"], str) and hit["text"].strip()]
        if compare:
            hits = prioritize_distinct_papers(hits, self.paper_key)

        trace = {
            "mode": mode, "dataset": self.dataset, "k1": self.k1, "k2": self.k2,
            "abstract_threshold": self.threshold if uses_abstracts else None,
            "abstract_dense_candidates": dense, "abstract_keyword_candidates": keyword,
            "abstract_candidates": dense if joint else initial,
            "fulltext_candidates": routes.get("body_dense", []) if joint else added,
            "searched_fulltext_corpus": fallback or (joint and not paper_id),
            "abstract_dense_enabled": self.abstract_dense if joint else uses_abstracts,
            "recall_routes": routes,
            "candidates": candidates, "retained_papers": retained,
            "timing_seconds": {
                "query_embedding": query_finished - start,
                "abstract": abstract_finished - query_finished,
                "fulltext_recall": recall_finished - abstract_finished,
                "within_paper_and_rerank": rerank_finished - recall_finished,
                "final_passages": perf_counter() - rerank_finished,
            },
        }
        return [self.evidence(hit) for hit in hits], trace

    @cached_property
    def paper_metadata(self):
        import pandas as pd

        path = self.root.parent / "processed" / "papers_meta.parquet"
        if not path.is_file():
            path = ROOT / "data" / "processed" / "papers_meta.parquet"
        if not path.is_file():
            return {}
        return pd.read_parquet(path).set_index("paper_id").to_dict("index")

    def evidence(self, hit):
        section = hit["section"] or "Full text"
        if self.dataset == "data-v1":
            return make_evidence(hit, section, hit["text"])

        paper_id = hit["paper_id"]
        metadata = self.paper_metadata.get(paper_id, {})
        acl_url = metadata.get("anthology_url")
        acl_url = acl_url if isinstance(acl_url, str) and acl_url.startswith("https://aclanthology.org/") else None
        if paper_id.startswith("s2:"):
            source_url = f"https://api.semanticscholar.org/CorpusID:{quote(paper_id[3:], safe='')}"
        else:
            source_url = f"https://arxiv.org/abs/{quote(paper_id, safe='/')}"
        authors = metadata.get("authors")
        published = metadata.get("publication_date")
        return {
            "paper_id": paper_id, "chunk_id": hit["chunk_id"], "title": hit["title"],
            "section": section, "text": hit["text"], "paper_url": acl_url or source_url,
            "text_url": source_url if acl_url else None,
            "authors": list(authors) if isinstance(authors, (list, tuple)) or hasattr(authors, "tolist") else [],
            "publication_date": published if isinstance(published, str) else "",
        }
