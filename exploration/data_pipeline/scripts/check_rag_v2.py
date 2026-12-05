"""Read-only live acceptance, not a quality benchmark; saves actual inputs/outputs."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "exploration/implementations"))
from researchpilot.adaptive_v2 import AdaptivePipeline
from researchpilot.paper_retrieval import PaperRetriever
from researchpilot.rag import Generator


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    r = PaperRetriever(args.index_root, k1=20, k2=10, dataset="data-v2")
    g = Generator()
    question = "In the original DPR paper, what training batch size and hard negative source are used?"
    report = {"kind": "functional acceptance, not accuracy evaluation", "question": question,
              "fulltext_vectors": r.fulltext.index.ntotal,
              "fulltext_papers": int(r.fulltext.meta.paper_id.nunique()),
              "chunk_strategy": r.fulltext.cfg["chunk_strategy"], "cases": {}}
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def save():
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    start = perf_counter()
    hits, trace = r.retrieve(question, "traditional")
    assert trace["searched_fulltext_corpus"]
    assert trace["recall_routes"]["body_dense"] and trace["recall_routes"]["title_abstract_bm25"]
    assert "abstract_index" not in r.__dict__, "Opt-out loaded the dense abstract index"
    result = g.answer(question, hits, evidence_budget=4096)
    assert 0 < result["evidence_tokens"] <= 4096
    report["cases"]["traditional"] = {**result, "retrieval": trace, "seconds": perf_counter() - start}
    save()
    print("PASS Traditional hybrid; abstract dense index not loaded", flush=True)

    result = AdaptivePipeline(r, g).run(question)
    trace = result["retrieval"]
    assert trace["rounds"][0]["queries"][0]["body_dense"]
    assert trace["rounds"][0]["queries"][0]["title_abstract_bm25"]
    assert len(trace["rounds"]) <= 2 and len(trace["llm_calls"]) <= 4 and trace["reranker_pairs"] <= 320
    assert 0 < result["evidence_tokens"] <= 4096
    for source in result["packed_sources"].values():
        rows = r.fulltext.meta[(r.fulltext.meta.paper_id == source["paper_id"])
                               & (r.fulltext.meta.chunk_id == source["chunk_id"])]
        assert len(rows) == 1
        original = rows.iloc[0]["text"]
        assert original[source["window_start"]:source["window_end"]] == source["text"]
        assert hashlib.sha256(original.encode()).hexdigest() == source["source_chunk_sha256"]
    assert "abstract_index" not in r.__dict__
    report["cases"]["adaptive-v2"] = result
    save()
    print(f"PASS Adaptive V2 invariants; status={result['status']}; calls={len(trace['llm_calls'])}", flush=True)

    r.abstract_dense = True
    _, trace = r.retrieve(question, "traditional")
    assert trace["abstract_dense_enabled"] and trace["recall_routes"]["abstract_dense"]
    assert trace["recall_routes"]["body_dense"] and trace["recall_routes"]["title_abstract_bm25"]
    report["cases"]["abstract_opt_in_retrieval"] = trace
    save()
    print("PASS abstract dense opt-in; mandatory routes retained", flush=True)


if __name__ == "__main__":
    main()
