"""Run single-pass hybrid Traditional RAG; --baseline selects the fixed old demo."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "exploration/implementations"))

from researchpilot.rag import run_cli

if __name__ == "__main__":
    raise SystemExit(run_cli("traditional", allow_baseline=True))
