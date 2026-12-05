#!/usr/bin/env bash
set -euo pipefail
date -u
systemctl is-active researchpilot-llm nginx docker
cd /opt/researchpilot/deployment/cloud
docker compose ps
docker compose exec -T researchpilot python scripts/check_service.py
curl --fail --silent --show-error http://127.0.0.1:8501/_stcore/health
printf '\n'
nvidia-smi --query-gpu=name,memory.total,memory.used,utilization.gpu --format=csv
docker stats --no-stream
free -h
df -h /
du -sh /opt/researchpilot/data /opt/researchpilot/models /opt/researchpilot/llama /var/lib/docker /var/lib/containerd
