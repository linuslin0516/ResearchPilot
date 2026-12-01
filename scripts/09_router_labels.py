"""Derive router training labels from QASPER (proposal §4 'Router').

One row per QASPER question, keeping the official train/dev/test split.
Labels come from the FIRST annotator (as in the chunking study); `annotator_agree` says whether all
annotators gave the same route, so you can filter to unambiguous questions.

  route            direct   : answerable, annotator cited no evidence (general knowledge / trivial)
                   single   : exactly 1 evidence paragraph
                   multi    : >= 2 evidence paragraphs
                   none     : unanswerable from the paper (use for unanswerable detection)
  needs_fulltext   False if every evidence item is (part of) the abstract, else True
  answer_type      extractive / abstractive / yes_no / none
  has_float_ev     evidence includes a table/figure caption

Output: data/processed/router_labels.csv
"""
import json, re
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
norm = lambda s: re.sub(r"\s+", " ", s).strip()


def route(ans):
    if ans["unanswerable"]:
        return "none"
    n = len(ans["evidence"])
    return "direct" if n == 0 else ("single" if n == 1 else "multi")


def answer_type(ans):
    if ans["unanswerable"]: return "none"
    if ans["extractive_spans"]: return "extractive"
    if ans["yes_no"] is not None: return "yes_no"
    return "abstractive"


rows = []
for split in ("train", "dev", "test"):
    data = json.load(open(ROOT / f"data/raw/qasper/qasper-{split}-v0.3.json", encoding="utf-8"))
    for pid, p in data.items():
        abstract = norm(p["abstract"])
        for qa in p["qas"]:
            answers = [a["answer"] for a in qa["answers"]]
            a0 = answers[0]
            ev = [norm(e) for e in a0["evidence"]]
            rows.append({
                "split": split, "paper_id": pid, "question_id": qa["question_id"], "question": qa["question"],
                "route": route(a0),
                "needs_fulltext": bool(ev) and not all(e and e in abstract for e in ev),
                "answer_type": answer_type(a0),
                "n_evidence": len(ev),
                "has_float_ev": any(e.startswith("FLOAT SELECTED") for e in ev),
                "n_annotators": len(answers),
                "annotator_agree": len({route(a) for a in answers}) == 1,
            })

df = pd.DataFrame(rows)
out = ROOT / "data/processed/router_labels.csv"
df.to_csv(out, index=False)
print(f"questions={len(df)} -> {out}")
print(pd.crosstab(df["split"], df["route"], margins=True).to_string())
ans = df[df["route"] != "none"]
print(f"multi share among questions with evidence: {(ans['route']=='multi').sum() / (ans['n_evidence']>0).sum():.1%}")
print("answer_type:", dict(Counter(df["answer_type"])))
print(f"needs_fulltext: {df['needs_fulltext'].mean():.1%} | annotator_agree: {df['annotator_agree'].mean():.1%} "
      f"(multi-annotator questions only: {df[df.n_annotators>1]['annotator_agree'].mean():.1%})")
