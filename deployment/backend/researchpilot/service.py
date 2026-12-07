"""Single supported deployment pipeline: Group A."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter

from researchpilot.rag import Generator


def build_retriever(*, abstract_dense=False):
    import torch
    import faiss
    from threadpoolctl import threadpool_limits
    from researchpilot.paper_retrieval import PaperRetriever

    threads = int(os.getenv("RAG_CPU_THREADS", "4"))
    if threads < 1:
        raise ValueError("RAG_CPU_THREADS must be positive")
    torch.set_num_threads(threads)
    faiss.omp_set_num_threads(threads)
    threadpool_limits(threads)
    root = Path(os.getenv("RAG_INDEX_ROOT", "/data/vectordb"))
    return PaperRetriever(root, abstract_dense=abstract_dense,
                          fulltext_directory=os.getenv("RAG_FULLTEXT_DIRECTORY") or None)


def answer(question, retriever, *, paper_id=None, generator=None, on_token=None, on_stage=None):
    question = question.strip()
    if not question:
        raise ValueError("Question must contain text")
    started = perf_counter()
    if on_stage:
        on_stage('retrieving', {})
    kwargs = {'on_stage': on_stage} if on_stage else {}
    candidates, trace = retriever.retrieve(question, paper_id=paper_id, **kwargs)
    retrieved = perf_counter()
    if on_stage:
        on_stage('retrieved', trace)
    # Group A: original prompt. Never pass the retrieval fragments to the generator.
    result = (generator or Generator()).answer(question, candidates, evidence_budget=4096,
                                               on_token=on_token, on_stage=on_stage)
    finished = perf_counter()
    trace.update(answer_mode="A", abstract_dense_enabled=retriever.abstract_dense,
                 llm_audit=False)
    trace["timing_seconds"].update(retrieval=retrieved-started,
                                  generation_with_packing=finished-retrieved,
                                  total=finished-started)
    return {**result, "retrieval": trace}


def main():
    parser = argparse.ArgumentParser(description="ResearchPilot deployment: Group A, 48→24, 4096 tokens")
    parser.add_argument("question")
    parser.add_argument("--paper-id")
    parser.add_argument("--abstract-dense", action="store_true", help="Optional abstract dense recall; default off")
    args = parser.parse_args()
    if not args.question.strip():
        parser.error("Question must contain text")
    result = answer(args.question, build_retriever(abstract_dense=args.abstract_dense),
                    paper_id=(args.paper_id or "").strip() or None)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
