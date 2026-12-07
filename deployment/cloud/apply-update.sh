#!/usr/bin/env bash
# Execute a verified release on the existing VM; keep the previous image on failure.
set -euo pipefail
release=${1:?release directory required}
version=${2:?commit required}
[[ $version =~ ^[0-9a-f]{40}$ ]]
[[ $release == "/opt/researchpilot/releases/$version" ]]
[[ -f "$release/DEPLOYED" ]] && exit 0
exec 9>/opt/researchpilot/update.lock
flock -n 9
exec > >(tee -a "$release/update.log") 2>&1
echo "Preparing ResearchPilot release $version"
systemctl start docker researchpilot-llm nginx
image="researchpilot-group-a:$version"
base=/opt/researchpilot/deployment/cloud/compose.yaml
previous=$(docker image inspect researchpilot-group-a:judges --format '{{.Id}}')
docker image tag "$previous" "researchpilot-group-a:before-$version"
tar -czf "$release/previous-deployment.tar.gz" -C /opt/researchpilot deployment
activated=0
rollback() {
    status=$?
    if [[ $status -ne 0 && $activated -eq 1 ]]; then
        echo 'Activation failed; restoring the previous deployment.'
        tar -xzf "$release/previous-deployment.tar.gz" -C /opt/researchpilot
        docker image tag "$previous" researchpilot-group-a:judges
        docker compose -p cloud -f "$base" up -d --no-build --force-recreate || true
    fi
    exit "$status"
}
trap rollback EXIT
timeout 900 docker build -t "$image" "$release/deployment"
cat > "$release/image.yaml" <<EOF
services:
  researchpilot:
    image: $image
EOF
preview=(docker compose -p cloud -f "$base" -f "$release/image.yaml")
timeout 180 "${preview[@]}" run --rm --pull never researchpilot python scripts/check_assets.py --hashes
ready=0
for attempt in {1..36}; do
    if curl -fsS --max-time 5 http://127.0.0.1:8000/health >/dev/null; then ready=1; break; fi
    sleep 5
done
[[ $ready -eq 1 ]]
timeout 60 "${preview[@]}" run --rm --pull never researchpilot python scripts/check_service.py
install -d -o 10001 -g 10001 "$release/reports"
timeout 600 "${preview[@]}" run --rm --pull never -v "$release/reports:/reports" \
    researchpilot python scripts/check_streaming.py --output /reports/streaming.json
activated=1
tar -xzf "$release/bundle.tar.gz" -C /opt/researchpilot
docker image tag "$image" researchpilot-group-a:judges
docker compose -p cloud -f "$base" up -d --no-build --force-recreate
healthy=0
for attempt in {1..24}; do
    if curl -fsS --max-time 5 http://127.0.0.1:8501/_stcore/health >/dev/null; then healthy=1; break; fi
    sleep 5
done
[[ $healthy -eq 1 ]]
printf '%s\n' "$version" > "$release/DEPLOYED"
echo "DEPLOYED $version; public-browser acceptance still required."
