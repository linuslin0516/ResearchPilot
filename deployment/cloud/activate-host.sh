#!/usr/bin/env bash
set -euo pipefail
cd /opt/researchpilot
id researchpilot >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin researchpilot
echo 'd98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785  models/Qwen3-8B-Q4_K_M.gguf' | sha256sum -c -
install -m 644 deployment/cloud/researchpilot-llm.service /etc/systemd/system/researchpilot-llm.service
systemctl daemon-reload
systemctl enable --now researchpilot-llm
if ! grep -q 'ssl_certificate' /etc/nginx/sites-available/default; then
    install -m 644 deployment/cloud/nginx.conf /etc/nginx/sites-available/default
fi
nginx -t
systemctl enable --now nginx
systemctl reload nginx
cd deployment/cloud
docker compose up -d --no-build
