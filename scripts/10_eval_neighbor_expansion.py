"""Compare three dense QASPER retrieval strategies under a shared token budget."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(Path(__file__).with_name("03_chunking_experiment.py")))
DEFAULT_BUDGET = 1024
MODEL = "BAAI/bge-base-en-v1.5"
METHODS = ("paragraph", "section-192-hdremb", "paragraph-plus-neighbors")


def ranked_order(order, units, expand):
    seen = set()
    for anchor in order:
        candidates = [anchor]
        if expand and units[anchor]["kind"] == "para":
            for neighbor in (anchor - 1, anchor + 1):
                if (0 <= neighbor < len(units)
                        and units[neighbor]["kind"] == "para"
                        and units[neighbor]["section_id"] == units[anchor]["section_id"]):
                    candidates.append(neighbor)
        for candidate in candidates:
            if candidate not in seen:
                seen.add(candidate)
                yield candidate


def take_budget(order, lengths, budget):
    selected = []
    used = 0
    for index in order:
        if used + lengths[index] <= budget:
            selected.append(index)
            used += lengths[index]
    return selected, used


def summarize(rows):
    return {
        "questions": len(rows),
        "coverage": round(float(np.mean([r[0] for r in rows])), 6),
        "full_at_50_percent": round(float(np.mean([r[1] for r in rows])), 6),
        "mean_context_tokens": round(float(np.mean([r[2] for r in rows])), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="test")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    args = parser.parse_args()
    if args.budget <= 0:
        parser.error("--budget must be positive")

    path = ROOT / f"data/raw/qasper/qasper-{args.split}-v0.3.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    model = SentenceTransformer(MODEL, device=args.device)
    model.max_seq_length = 512
    tokenizer = model.tokenizer
    scores = {method: {"overall": [], "multi_paragraph": []} for method in METHODS}
    papers_evaluated = 0
    for paper in data.values():
        text, units = BASE["build_doc"](paper)
        paragraph_spans = {(u["start"], u["end"]) for u in units if u["kind"] == "para"}
        questions = []
        for qa in paper["qas"]:
            answer = qa["answers"][0]["answer"]
            if answer["unanswerable"]:
                continue
            spans = BASE["gold_spans"](answer["evidence"], units)
            if spans:
                multi_paragraph = len(set(spans) & paragraph_spans) >= 2
                questions.append((BASE["QUERY_PREFIX"] + qa["question"], spans, multi_paragraph))
        if not questions:
            continue

        query_vecs = model.encode([q for q, _, _ in questions], normalize_embeddings=True)
        for strategy in METHODS[:2]:
            chunks = BASE["STRATEGIES"][strategy](tokenizer, paper["title"], text, units)
            bodies = ["\n".join(text[s:e] for s, e in c["spans"]) for c in chunks]
            lengths = [BASE["ntok"](tokenizer, body) for body in bodies]
            vectors = model.encode(
                [c["header"] + body for c, body in zip(chunks, bodies)],
                batch_size=64,
                normalize_embeddings=True,
            )
            methods = METHODS[::2] if strategy == "paragraph" else (strategy,)
            for query_vec, (_, spans, multi_paragraph) in zip(query_vecs, questions):
                order = np.argsort(-(vectors @ query_vec), kind="stable")
                for method in methods:
                    expand = method == "paragraph-plus-neighbors"
                    selected, used = take_budget(ranked_order(order, units, expand), lengths, args.budget)
                    cov, full = BASE["coverage"]([chunks[i]["spans"] for i in selected], spans)
                    scores[method]["overall"].append((cov, full, used))
                    if multi_paragraph:
                        scores[method]["multi_paragraph"].append((cov, full, used))
        papers_evaluated += 1
        if papers_evaluated % 25 == 0:
            print(f"{args.split}: evaluated {papers_evaluated} papers", flush=True)

    result = {
        "dataset": "QASPER v0.3",
        "split": args.split,
        "model": MODEL,
        "context_budget_tokens": args.budget,
        "papers_evaluated": papers_evaluated,
        "methods": {method: {group: summarize(rows) for group, rows in groups.items()}
                    for method, groups in scores.items()},
    }
    suffix = "" if args.budget == DEFAULT_BUDGET else f"_{args.budget}"
    output = ROOT / f"data/processed/qasper_neighbor_expansion_{args.split}{suffix}.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
