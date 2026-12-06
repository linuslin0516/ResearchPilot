#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
compose_package=docker-compose-v2
if ! apt-cache show "$compose_package" >/dev/null 2>&1; then
    compose_package=docker-compose
fi
apt-get install -y --no-install-recommends docker.io "$compose_package" nginx certbot python3-certbot-nginx curl ca-certificates libgomp1
systemctl enable --now docker
download_checked() {
    local destination="$1" expected="$2" url="$3"
    if test -f "$destination" && echo "$expected  $destination" | sha256sum --check --status; then
        echo "Verified existing $destination"
        return
    fi
    curl -fsSL --retry 3 -o "$destination.part" "$url"
    echo "$expected  $destination.part" | sha256sum -c -
    mv "$destination.part" "$destination"
}
install -d -m 755 /opt/researchpilot/models /opt/researchpilot/llama /opt/researchpilot/reports
cd /opt/researchpilot/llama
download_checked llama.tar.gz 894a5a682bf6dd95782b2f3225da8eb042ec99dc1d934b0d6d8ac1088a2b9ef9 https://github.com/ggml-org/llama.cpp/releases/download/b12977/llama-b12977-bin-ubuntu-cuda-12.8-x64.tar.gz
download_checked cudart.tar.gz 55bdcd57443b431f9397a7256dc9d292ceb9b001e452405be0d72662bc948964 https://github.com/ggml-org/llama.cpp/releases/download/b12977/cudart-llama-b12977-bin-ubuntu-cuda-12.8-x64.tar.gz
tar xzf llama.tar.gz
tar xzf cudart.tar.gz
find /opt/researchpilot/llama -name llama-server -o -name 'libcudart*' -o -name 'libggml-cuda*'
cd /opt/researchpilot/models
download_checked Qwen3-8B-Q4_K_M.gguf d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785 https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/7c41481f57cb95916b40956ab2f0b139b296d974/Qwen3-8B-Q4_K_M.gguf
