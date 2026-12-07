"""Real Qwen streaming acceptance; no mocked model or hand-picked evidence."""
import argparse
import json
import sys
from pathlib import Path
from time import perf_counter
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from researchpilot.rag import Generator
from researchpilot.service import answer, build_retriever


class RecordedGenerator(Generator):
    def stream_request(self, payload, on_token):
        self.sent = payload
        return super().stream_request(payload, on_token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter()
    retriever = build_retriever()
    report = {"load_seconds": perf_counter() - started, "results": []}
    questions = [
        "How does BERT choose masked token positions, and how are the selected tokens replaced?",
        "What is ResearchPilot's exact production cost per question in December 2026?",
    ]
    for question in questions:
        started = perf_counter()
        chunks, stages = [], []
        def on_token(text):
            chunks.append({"seconds": perf_counter() - started, "text": text})
        def on_stage(stage, data):
            stages.append({"stage": stage, "seconds": perf_counter() - started})
        generator = RecordedGenerator()
        result = answer(question, retriever, generator=generator, on_token=on_token, on_stage=on_stage)
        result["question"] = question
        assert "".join(c["text"] for c in chunks).strip() == result["answer"]
        assert generator.sent["stream"] is True
        details = result["retrieval"]["candidate_details"]
        assert len(details) <= 48
        chosen = sorted((d for d in details if d["selection_order"] is not None),
                        key=lambda d: d["selection_order"])
        assert len(chosen) <= 24
        context = generator.sent["messages"][1]["content"]
        for key, evidence in result["prompt_evidence"].items():
            assert any(d["paper_id"] == evidence["paper_id"] and d["chunk_id"] == evidence["chunk_id"]
                       and d["text"] == evidence["text"] for d in chosen)
            assert evidence["text"] in context and f"[{key}]" in context
            frame = retriever.fulltext.meta
            match = frame[(frame.paper_id == evidence["paper_id"]) & (frame.chunk_id == evidence["chunk_id"])]
            assert any(match.text == evidence["text"])
        assert set(result["sources"]) <= set(result["prompt_evidence"])
        report["results"].append({"result": result, "stages": stages, "stream_events": chunks,
                                  "sent_request": generator.sent, "integrity_checks_passed": True})
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                         default=lambda v: v.tolist()), encoding="utf-8")
        print(json.dumps({"question": question, "answer": result["answer"],
                          "stream_events": len(chunks), "first_visible_seconds": chunks[0]["seconds"],
                          "timing": result["retrieval"]["timing_seconds"],
                          "sent_evidence": len(result["prompt_evidence"]),
                          "cited_ids": list(result["sources"])}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
