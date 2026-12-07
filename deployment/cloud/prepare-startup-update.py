"""Package a committed deployment as a bounded, hash-checked VM startup update.

This only writes a local script. Inspect existing VM metadata before installing it.
The bundle contains deployment code, never repository credentials or model weights.
"""
import argparse
import base64
import hashlib
from pathlib import Path
import subprocess
import textwrap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    version = subprocess.check_output(["git", "rev-parse", "--verify", args.commit + "^{commit}"], cwd=root,
                                      text=True).strip()
    if len(version) != 40 or any(c not in "0123456789abcdef" for c in version):
        raise ValueError("Expected a full commit SHA")
    subprocess.run(["git", "cat-file", "-e", version + ":deployment/cloud/apply-update.sh"], cwd=root, check=True)
    bundle = subprocess.check_output(["git", "archive", "--format=tar.gz", version, "deployment"], cwd=root)
    digest = hashlib.sha256(bundle).hexdigest()
    encoded = "\n".join(textwrap.wrap(base64.b64encode(bundle).decode(), 76))
    script = f'''#!/usr/bin/env bash
set -euo pipefail
release=/opt/researchpilot/releases/{version}
[[ -f "$release/DEPLOYED" ]] && exit 0
install -d "$release"
base64 --decode > "$release/bundle.tar.gz" <<'RESEARCHPILOT_BUNDLE'
{encoded}
RESEARCHPILOT_BUNDLE
echo '{digest}  '"$release/bundle.tar.gz" | sha256sum -c -
tar -xzf "$release/bundle.tar.gz" -C "$release"
bash "$release/deployment/cloud/apply-update.sh" "$release" '{version}'
'''
    if len(script.encode()) > 256 * 1024:
        raise ValueError("Startup script exceeds the Compute Engine metadata limit")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(script, encoding="utf-8", newline="\n")
    print(f"Commit: {version}\nBundle SHA256: {digest}\nScript bytes: {len(script.encode())}\nOutput: {args.output}")


if __name__ == "__main__":
    main()
