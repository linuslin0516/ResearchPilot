"""Run Adaptive RAG with abstract-first paper retrieval and full-text backfill."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "exploration/implementations"))

from researchpilot.rag import run_cli

if __name__ == "__main__":
    raise SystemExit(run_cli("adaptive"))
