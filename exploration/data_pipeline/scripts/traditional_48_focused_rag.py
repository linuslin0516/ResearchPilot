"""Focused hybrid recall, bounded reranking and one itemized answer."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "exploration/implementations"))
from researchpilot.rag import run_cli
if __name__ == "__main__":
    raise SystemExit(run_cli("traditional-48-focused"))
