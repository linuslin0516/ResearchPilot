"""Wait for the fetch process to exit, then build the hierarchical indexes.

python scripts/11_finalize_after_fetch.py <fetch_pid>
Log: data/processed/ai_finalize.log
"""
import subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
pid = int(sys.argv[1])


def alive(p):
    out = subprocess.run(["tasklist", "/FI", f"PID eq {p}", "/NH"], capture_output=True, text=True).stdout
    return str(p) in out


while alive(pid):
    time.sleep(60)
print(time.strftime("%H:%M:%S"), "fetch finished; building papers_abstracts + papers_fulltext", flush=True)
rc = subprocess.run([sys.executable, str(ROOT / "exploration/data_pipeline/scripts/04_build_vectordb.py"), "--only", "papers_abstracts,papers_fulltext"],
                    cwd=ROOT).returncode
print(time.strftime("%H:%M:%S"), f"index build exit code {rc}", flush=True)
print("FINALIZE_DONE" if rc == 0 else "FINALIZE_FAILED", flush=True)
