# GCP judge demo: Group A + Qwen3-8B

## Current GPU configuration (not yet deployed or GPU-validated)

Cloud Compose now builds CUDA 12.8 PyTorch, exposes GPU 0 to the application,
and requires `RAG_DEVICE=cuda` for both BGE embedding and CrossEncoder inference.
Reranking uses batches of 16 to reduce peak memory. FAISS and lexical search
remain on CPU. Qwen still runs as a separate host service on the same GPU.
Explicit NVIDIA device mappings preserve container GPU access across systemd
reloads. The cloud health check verifies both CUDA availability and web health.
After changes, verify the running web container (not only a temporary container):

```bash
sudo docker compose exec -T researchpilot python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))"
```

The accepted deployment and measurements below describe the earlier CPU retrieval build.

On a new GPU VM, run `bootstrap-host.sh`, then configure Docker GPU access:

```bash
sudo bash /opt/researchpilot/deployment/cloud/configure-gpu.sh
cd /opt/researchpilot/deployment/cloud
sudo docker compose build
sudo docker compose run --rm researchpilot python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))"
```

After assets and Qwen are ready, run an actual query and monitor `nvidia-smi`.
CUDA device selection fails explicitly if container GPU access is missing. Reduce
`RAG_RERANK_BATCH_SIZE` to 8 if peak memory is too high. Actual latency, memory
use and answer/citation checks remain to be measured on the target L4.
Toolkit setup follows [NVIDIA's installation guide](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html);
GPU reservation follows [Docker Compose GPU support](https://docs.docker.com/compose/how-tos/gpu-support/).

The complete application runs on GCP. A judge needs only a browser. No local GPU, university network, GitHub login, API key, or software installation is required. The selected model is the same Qwen3-8B Q4_K_M file used on the local RTX 3080; it is not Qwen3-14B.

## Accepted deployment

- Application source: Michael `c360f4dcedf93cb6d69c3b783eb9ee1692916f4f` (Group A with five examples and response timing).
- Project `cs6120-nlp-lab1`, VM `researchpilot-judges`, zone `us-central1-c`.
- `g2-standard-8`: one NVIDIA L4, 8 vCPUs, 32 GiB RAM, 100 GB balanced persistent disk.
- Ubuntu 24.04 image `common-cu129-ubuntu-2404-nvidia-580-v20261125` from `deeplearning-platform-release`; observed NVIDIA driver 580.178.04.
- Public URL: <https://researchpilot-34-71-254-105.sslip.io/>. Regional static IP: `34.71.254.105`.
- Nginx exposes HTTPS and redirects HTTP. Streamlit and llama.cpp listen only on `127.0.0.1`, ports 8501 and 8000 respectively. Only 80/443 are publicly allowed; SSH is restricted to Google IAP.
- The CPU application runs in Docker with host networking to reach the loopback-only model service. The model runs as a separate unprivileged systemd service on the same VM. No VM service account or GitHub credentials are needed at runtime.
- Model, runtime release, SHA256, context and sampling settings: [model.json](model.json). Evidence budget 4096, output cap 1024, context 8192, reasoning off, one inference slot. Group A is a single non-streaming completion; it does not include the earlier experimental 14B streaming changes.

## Data and validation

Use the **original** data-v2 abstract corpus plus separately built `section-384-hdremb` full-text index, not the older 192 index and not titlefix. Required assets are in [../configs/assets.json](../configs/assets.json). All seven original SHA256 values passed inside the cloud application container. There are 10,679 abstract vectors and 419,133 body vectors covering 10,679 papers; both indexes have 768 dimensions. Required index and metadata files total 901,460,108 bytes.

Mounted layout:

```text
/opt/researchpilot/
  deployment/                 # this standalone deployment tree
  data/vectordb/papers_abstracts/{config.json,meta.parquet,index.faiss}
  data/vectordb/papers_fulltext_384/{config.json,meta.parquet,index.faiss}
  data/processed/papers_meta.parquet
  models/Qwen3-8B-Q4_K_M.gguf
  llama/                      # official Linux CUDA 12.8 release binaries
  reports/acceptance.json      # real requests and citation checks; not mock responses
```

The existing original assets were transferred over IAP; this repository does not contain their large binaries. Do not replace them with a similarly named archive without checking hashes. Hugging Face embedding/reranker downloads are persisted in the Docker `cloud_model-cache` volume. Cloud weights SHA256 matches the locally measured Qwen file exactly.

## Reproduce on a prepared GPU VM

Copy only `deployment/` and the verified data files into the layout above. Keep credentials, `.git`, `.env`, SSH keys, unrelated experiments and model weights out of Git. The base VM must already have a working NVIDIA driver (`nvidia-smi`). Run on the VM:

```bash
sudo bash /opt/researchpilot/deployment/cloud/bootstrap-host.sh
cd /opt/researchpilot/deployment/cloud
sudo docker compose build
sudo docker compose run --rm --pull never researchpilot python scripts/check_assets.py --hashes
sudo docker compose run --rm --pull never researchpilot python scripts/check_ui.py
sudo bash activate-host.sh
# Wait until the model has finished loading:
sudo docker compose exec -T researchpilot python scripts/check_service.py
```

Only after local preflight succeeds, allow TCP 80/443 to this VM's public-front-end network tag. Never expose 8000 or 8501. With a DNS name resolving to the reserved IP, configure HTTPS:

```bash
sudo certbot --nginx -d YOUR_DNS_NAME --non-interactive --agree-tos --register-unsafely-without-email --redirect
```

This creates an ordinary Let's Encrypt account/certificate; the operator must accept its terms. The demo uses a free sslip.io address backed by the static IP. For long-term hosting, use an owned domain. Certificates and private keys remain on the VM, outside Git.

Run the optional real acceptance checks after the model is ready:

```bash
sudo install -d -o 10001 -g 10001 /opt/researchpilot/reports
sudo docker compose run --rm --pull never \
  -v /opt/researchpilot/deployment/cloud:/acceptance:ro \
  -v /opt/researchpilot/reports:/reports \
  researchpilot python /acceptance/acceptance.py
```

The script records the actual messages submitted to Qwen and checks that each cited text exactly matches both an indexed chunk and the sent prompt. This is an integrity check, not a guarantee of semantic support. Review the answer against those texts separately.

## Start and stop for the presentation

Presentation: **December 7, 2026, 15:00–18:00 America/Los_Angeles (PST)**. The user chose manual start/stop and explicitly declined new IAM permissions. **No instance schedule or new IAM role was created.**

Start around **14:30 PST**, then open the public page and submit a sample question to warm the application cache. First requests load the CPU retrieval models and take longer. A stopped GPU VM releases its GPU capacity, so starting can fail if the zone is out of stock. The successful reset test does not guarantee future GPU capacity. Check before the presentation and allow time for recovery.

From an authenticated Cloud SDK, or use the Start/Stop buttons in Compute Engine:

```bash
gcloud compute instances start researchpilot-judges --project=cs6120-nlp-lab1 --zone=us-central1-c
gcloud compute instances stop researchpilot-judges --project=cs6120-nlp-lab1 --zone=us-central1-c
```

The VM has a **four-hour maximum run duration**, with STOP as its termination action. Starting at 14:30 leaves the scheduled presentation within that limit. Stop manually after 18:00. If starting much earlier, first adjust the limit while the VM is stopped so it will not interrupt the presentation. The URL is unavailable while the VM is stopped; data and the reserved IP persist.

Docker, Nginx and the Qwen systemd service start automatically at boot. A just-started Qwen endpoint returns 503 while loading; do not treat the web health endpoint alone as model readiness. Use `check_service.py` and a real sample question before judges arrive.

## Costs and troubleshooting

The official US-central G2 on-demand list price checked on December 5 was **$0.853624312/hour** for this complete VM including L4, vCPU and RAM. Disk, static IPv4 and outbound network traffic are additional. Three presentation hours cost about $2.56 in VM time; 3.5 hours including warmup cost about $2.99. The billing page showed $48.11 remaining before deployment; billing updates can lag. The original stopped `researchpilot-l4` VM in Europe still has a separate 100 GB disk, which also incurs storage charges. Credits are not a hard spending cap.

Official references: [G2 pricing](https://cloud.google.com/products/compute/pricing/accelerator-optimized), [VM runtime limits](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime).

```bash
# On the VM:
systemctl status researchpilot-llm nginx docker
journalctl -u researchpilot-llm -n 100 --no-pager
cd /opt/researchpilot/deployment/cloud
sudo docker compose ps
sudo docker compose logs --tail 100
sudo docker stats --no-stream
nvidia-smi
free -h
df -h /
```

The inference endpoint must remain private. If external access fails, check VM state, DNS, 80/443 firewall rules, Nginx and Streamlit in that order. If answers fail, check the private Qwen health/model endpoint, asset preflight and container logs. Do not fix connectivity by exposing the model API.
