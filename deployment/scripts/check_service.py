"""Check llama.cpp health, template and tokenizer without generating an answer."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import json
from urllib.request import Request, urlopen
from researchpilot.rag import Generator


def main():
    g = Generator()
    headers = {}
    import os
    if key := os.getenv("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    with urlopen(Request(g.base + "/health", headers=headers), timeout=10) as response:
        health = json.load(response)
    with urlopen(Request(g.base + "/v1/models", headers=headers), timeout=10) as response:
        models = json.load(response)
    if g.model not in {row["id"] for row in models["data"]}:
        raise ValueError("Configured LLM_MODEL is not served by this endpoint")
    template = g.request("/apply-template", {"messages": [{"role": "user", "content": "Health check"}]})
    count = g.count(template["prompt"], add_special=True)
    if count < 1: raise ValueError("Tokenizer returned no tokens")
    print(json.dumps({"health": health, "model": g.model, "template_tokens": count,
                      "generation_calls": 0}))


if __name__ == "__main__": main()
