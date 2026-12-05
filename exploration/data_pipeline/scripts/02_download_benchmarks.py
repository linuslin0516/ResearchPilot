"""Download the two evaluation benchmarks.

QASPER v0.3 (Dasigi et al., 2021, CC BY 4.0) -> data/raw/qasper/
LitSearch   (Ajith et al., 2024)             -> data/raw/litsearch/  (query, corpus_clean as JSONL)
"""
import json, tarfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data/raw"

QASPER_URLS = [
    "https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz",
    "https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz",
]


def qasper():
    d = RAW / "qasper"
    d.mkdir(parents=True, exist_ok=True)
    for url in QASPER_URLS:
        tgz = d / url.rsplit("/", 1)[-1]
        if not tgz.exists():
            urllib.request.urlretrieve(url, tgz)
        with tarfile.open(tgz) as t:
            t.extractall(d, filter="data")
    for p in sorted(d.rglob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data and "qas" in next(iter(data.values())):
            nq = sum(len(v["qas"]) for v in data.values())
            print(f"QASPER {p.name}: papers={len(data)} questions={nq}")


def litsearch():
    from datasets import load_dataset
    d = RAW / "litsearch"
    d.mkdir(parents=True, exist_ok=True)
    for cfg in ["query", "corpus_clean"]:
        ds = load_dataset("princeton-nlp/LitSearch", cfg, split="full")
        out = d / f"{cfg}.jsonl"
        ds.to_json(out, force_ascii=False)
        print(f"LitSearch {cfg}: rows={len(ds)} cols={ds.column_names}")


if __name__ == "__main__":
    qasper()
    litsearch()
