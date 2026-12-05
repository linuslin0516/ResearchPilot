"""Read-only preflight; optional checksum manifest. Does not load an LLM or embedder."""
import argparse
import hashlib
import json
import os
from pathlib import Path


def main():
    import faiss
    import pandas as pd
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hashes", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    expected = json.loads((Path(__file__).resolve().parents[1] / "configs/assets.json").read_text())
    root = Path(os.getenv("RAG_INDEX_ROOT", "/data/vectordb"))
    body = Path(os.getenv("RAG_FULLTEXT_DIRECTORY") or root / "papers_fulltext_384")
    paths = [root/"papers_abstracts"/n for n in ("config.json", "meta.parquet", "index.faiss")]
    paths += [body/n for n in ("config.json", "meta.parquet", "index.faiss")]
    paths.append(root.parent/"processed/papers_meta.parquet")
    for path in paths:
        if not path.is_file(): raise FileNotFoundError(path)
    config = json.loads((body/"config.json").read_text(encoding="utf-8"))
    abstract_config = json.loads(paths[0].read_text(encoding="utf-8"))
    for key in ("model", "chunk_strategy"):
        if config.get(key) != expected[key]: raise ValueError(f"Unexpected {key}: {config.get(key)}")
    if abstract_config["model"] != config["model"]:
        raise ValueError("Abstract/fulltext embedding models disagree")
    frames = [pd.read_parquet(p, columns=["paper_id"]) for p in (paths[1], body/"meta.parquet", paths[-1])]
    ids = [set(f.paper_id) for f in frames]
    if len(ids[1]) != expected["papers"] or ids[0] != ids[1] or not ids[1] <= ids[2]:
        raise ValueError("Paper coverage differs between abstracts, body and citation metadata")
    sizes = []
    for directory, frame in ((root/"papers_abstracts", frames[0]), (body, frames[1])):
        index = faiss.read_index(str(directory/"index.faiss"))
        if index.ntotal != len(frame) or index.d != expected["dimension"]:
            raise ValueError(f"Index/metadata mismatch: {directory}")
        sizes.append(index.ntotal)
        del index
    if sizes[1] != expected["fulltext_vectors"]:
        raise ValueError("Unexpected number of body vectors")
    assets = []
    names = ["papers_abstracts/"+n for n in ("config.json", "meta.parquet", "index.faiss")]
    names += ["papers_fulltext_384/"+n for n in ("config.json", "meta.parquet", "index.faiss")]
    names += ["processed/papers_meta.parquet"]
    for name, path in zip(names, paths):
        row = {"path": str(path), "bytes": path.stat().st_size}
        if args.hashes:
            h = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(8*1024*1024), b""): h.update(block)
            row["sha256"] = h.hexdigest()
            if h.hexdigest() != expected["original_asset_sha256"][name]:
                raise ValueError(f"Asset differs from original Group A corpus: {name}")
        assets.append(row)
    result = {"passed": True, "papers": len(ids[1]), "vectors": sizes,
              "expected": expected, "assets": assets,
              "note": "Counts/settings do not prove original vs titlefix identity; preserve hashes and provenance."}
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
