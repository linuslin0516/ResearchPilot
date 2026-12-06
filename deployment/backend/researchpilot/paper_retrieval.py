"""Group A hybrid recall, optional abstract dense, bounded CrossEncoder reranking."""
import json, os, re
from pathlib import Path
from functools import cached_property
from urllib.parse import quote
KEYWORD = re.compile(r"[\w]+(?:[-.][\w]+)*")
RERANKER_MODEL = "BAAI/bge-reranker-base"
RERANKER_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"

def resolve_device(requested):
    import torch
    if requested not in ("auto", "cpu", "cuda"):
        raise ValueError("RAG_DEVICE must be auto, cpu, or cuda")
    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("RAG_DEVICE=cuda requires CUDA-enabled PyTorch and container GPU access")
    return ("cuda" if torch.cuda.is_available() else "cpu") if requested == "auto" else requested

class PaperRetriever:
    def __init__(self, index_root, *, abstract_dense=False, fulltext_directory=None):
        from researchpilot.fulltext import FullTextStore
        from sentence_transformers import SentenceTransformer
        self.device = resolve_device(os.getenv("RAG_DEVICE", "auto"))
        self.rerank_batch_size = int(os.getenv("RAG_RERANK_BATCH_SIZE", "32"))
        if not 1 <= self.rerank_batch_size <= 48:
            raise ValueError("RAG_RERANK_BATCH_SIZE must be between 1 and 48")
        self.root = Path(index_root)
        self.dataset, self.paper_key = "data-v2", "paper_id"
        self.abstract_dir, self.k1 = "papers_abstracts", 48
        self.abstract_dense = abstract_dense
        directory = Path(fulltext_directory) if fulltext_directory else self.root / "papers_fulltext_384"
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        if config.get("chunk_strategy") != "section-384-hdremb" or config.get("model") != "BAAI/bge-base-en-v1.5":
            raise ValueError("Deployment requires section-384-hdremb and BAAI/bge-base-en-v1.5.")
        embedder = SentenceTransformer(config["model"], device=self.device)
        embedder.max_seq_length = config.get("max_seq_length", 512)
        self.fulltext = FullTextStore(directory, model=embedder, paper_key=self.paper_key)
        if self.fulltext.index.ntotal != len(self.fulltext.meta):
            raise ValueError("Full-text index and metadata have different row counts.")

    def retrieve(self, question, paper_id=None):
        return self.focused_recall.retrieve(question, paper_id)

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


    @cached_property
    def reranker(self):
        from sentence_transformers import CrossEncoder

        return CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, max_length=512, device=self.device)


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


    @cached_property
    def focused_recall(self):
        from researchpilot.optimized48 import FocusedRecall
        return FocusedRecall(self)


    @cached_property
    def paper_metadata(self):
        import pandas as pd

        path = self.root.parent / "processed" / "papers_meta.parquet"
        if not path.is_file():
            return {}
        return pd.read_parquet(path).set_index("paper_id").to_dict("index")


    def evidence(self, hit):
        section = hit["section"] or "Full text"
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
