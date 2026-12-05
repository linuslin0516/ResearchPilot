"""Exercise real indexes and the live llama.cpp API; save local evidence traces.

Run from the repository root: python scripts/check_live_rag.py
Requires the data-v1 indexes, cached/downloadable BGE model, and running Qwen API.
This is basic acceptance, not a benchmark or a substitute for claim-level review.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "exploration/implementations"))
from researchpilot.rag import CITATION, NO_EVIDENCE, Generator, Retriever


class RecordedGenerator(Generator):
    def __init__(self):
        super().__init__()
        self.calls = []

    def request(self, path, payload):
        response = super().request(path, payload)
        if path == "/v1/chat/completions":
            self.calls.append({"request": payload, "response": response})
        return response


CASES = [
    ("abstract", "What approaches are used to evaluate factual consistency in abstractive summarization?", "abstract", None),
    ("paper_fulltext", "Why can ROUGE be misleading when evaluating summaries of scientific articles, and what alternatives does this paper discuss?", "fulltext", "L16-1130"),
    ("insufficient", "What exact RTX 5090 GPU memory consumption and electricity cost in US dollars were reported for the experiments?", "fulltext", "L16-1130"),
    ("two_stage", "What limitations of ROUGE are discussed in Revisiting Summarization Evaluation for Scientific Articles?", "fulltext", None),
]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    retriever = Retriever()
    report = {"abstract_vectors": retriever.index.ntotal,
              "fulltext_vectors": retriever.fulltext.index.ntotal,
              "embedding_device": str(retriever.embedder.device), "cases": []}
    out = ROOT / "data/raw/acceptance/recheck-live-rag.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    for name, question, mode, paper_id in CASES:
        start = time.perf_counter()
        candidates = retriever.retrieve(question, mode, paper_id)
        retrieved = time.perf_counter()
        generator = RecordedGenerator()
        result = generator.answer(question, candidates)
        require(len(generator.calls) == 1, f"{name}: expected one real generation call")
        sent = generator.calls[0]["request"]["messages"][-1]["content"]
        require(0 < result["evidence_tokens"] <= 2048, f"{name}: evidence budget invalid")
        require(set(CITATION.findall(result["answer"])) == set(result["sources"]),
                f"{name}: citation/source mismatch")
        for key, source in result["sources"].items():
            block = f"[{key}] {source['title']} | {source['section']}\n{source['text']}"
            require(block in sent, f"{name}: displayed source ID/text was not sent to model")
            is_abstract = source["section"] == "Abstract"
            frame = retriever.abstracts if is_abstract else retriever.fulltext.meta
            field = "abstract" if is_abstract else "text"
            require(((frame.anthology_id == source["paper_id"]) &
                     (frame[field] == source["text"])).any(), f"{name}: source differs from index")
        if name == "insufficient":
            require(result["answer"] == NO_EVIDENCE and not result["sources"],
                    "Insufficient-evidence case did not refuse without citations")
        else:
            require(bool(result["sources"]), f"{name}: no citations returned")
        if mode == "fulltext" and name != "insufficient":
            require(any(s["paper_id"] == "L16-1130" and s["section"] != "Abstract"
                        for s in result["sources"].values()), f"{name}: expected real body evidence")
        item = {"name": name, "question": question, "mode": mode, "paper_id": paper_id,
                "candidate_count": len(candidates),
                "candidate_body_count": sum(c["section"] != "Abstract" for c in candidates),
                "retrieval_seconds": retrieved - start, "total_seconds": time.perf_counter() - start,
                "candidates": candidates, "result": result, "live_generation_calls": generator.calls,
                "evidence_sha256": {k: hashlib.sha256(s["text"].encode()).hexdigest()
                                    for k, s in result["sources"].items()}}
        report["cases"].append(item)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"PASS {name}: {len(candidates)} candidates, {result['evidence_tokens']} evidence tokens, "
              f"{item['total_seconds']:.3f}s", flush=True)
    print(f"PASS all four live cases; local trace: {out}")


if __name__ == "__main__":
    main()
