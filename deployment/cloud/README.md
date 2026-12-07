[English](README.md) | [简体中文](README.zh-CN.md)

# GCP judge demo: Group A + Qwen3-8B

The complete application runs on GCP. A judge needs only a browser. No local GPU, university network, GitHub login, API key, or software installation is required. The selected model is the same Qwen3-8B Q4_K_M file used on the local RTX 3080; it is not Qwen3-14B.

## Accepted deployment

- Application release: Michael `8544dda95720d33bba8e3a43e46358c4014b3f82`, including `6bc77ab` (real RAG process display and SSE streaming). See [December 7 migration acceptance](../docs/L4_MIGRATION_2026-12-07.md).
- Project `cs6120-nlp-lab1`, VM `researchpilot-judges-b`, zone `us-central1-b`. The old central and European instances were deleted after acceptance; their disks remain as backups.
- `g2-standard-8`: one NVIDIA L4, 8 vCPUs, 32 GiB RAM, 100 GB balanced persistent disk.
- Ubuntu 24.04 image `common-cu129-ubuntu-2404-nvidia-580-v20261125` from `deeplearning-platform-release`; observed NVIDIA driver 580.178.04.
- Public URL: <https://researchpilot-34-71-254-105.sslip.io/>. Regional static IP: `34.71.254.105`.
- Nginx exposes HTTPS and redirects HTTP. Streamlit and llama.cpp listen only on `127.0.0.1`, ports 8501 and 8000 respectively. Only 80/443 are publicly allowed; SSH is restricted to Google IAP.
- The CPU application runs in Docker with host networking to reach the loopback-only model service. The model runs as a separate unprivileged systemd service on the same VM. No VM service account or GitHub credentials are needed at runtime.
- Model, runtime release, SHA256, context and sampling settings: [model.json](model.json). Evidence budget 4096, output cap 1024, context 8192, reasoning off, one inference slot. Group A makes one completion call. The December 7 frontend adds real SSE streaming and an inspectable RAG trace; synchronous CLI behavior remains available. This uses the same Qwen3-8B, not the earlier 14B experiment. See [update validation](../docs/STREAMING_VALIDATION_2026-12-07.md) for the distinction between local validation and the live cloud version.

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

On December 7, the user requested keeping the replacement VM running after deployment, including through December 8 at 19:00 PST. It is already running and warm. **Do not stop it after a test.** First requests after a restart load the CPU retrieval models and take longer. Stopping releases GPU capacity, so starting again can fail if the zone is out of stock.

From an authenticated Cloud SDK, or use the Start/Stop buttons in Compute Engine:

```bash
gcloud compute instances start researchpilot-judges-b --project=cs6120-nlp-lab1 --zone=us-central1-b
gcloud compute instances stop researchpilot-judges-b --project=cs6120-nlp-lab1 --zone=us-central1-b
```

The replacement has **no maximum runtime or scheduled stop**. The old four-hour limit no longer applies. Stop manually when the user requests it; charges continue until then. The URL is unavailable while stopped; data and the reserved IP persist.

Docker, Nginx and the Qwen systemd service start automatically at boot. A just-started Qwen endpoint returns 503 while loading; do not treat the web health endpoint alone as model readiness. Use `check_service.py` and a real sample question before judges arrive.

## Costs and troubleshooting

### Stage an update while the existing L4 is stopped

If zonal GPU capacity prevents booting, `prepare-startup-update.py` can package a **committed** deployment as a local startup script below the 256 KB metadata limit. Inspect instance metadata first: do not overwrite an unrelated startup script. Install the generated file with `gcloud compute instances add-metadata ... --metadata-from-file=startup-script=FILE`. This changes no IAM roles and does not start the VM or reserve GPU capacity.

On the next successful boot, the script verifies the embedded archive hash and builds a separate image. It checks original corpus hashes, the private Qwen API and two genuine streaming RAG requests before replacing the application container. Activation failure restores the old image/configuration. Logs and raw answers are under `/opt/researchpilot/releases/COMMIT/`; `DEPLOYED` is written only after local web health passes. Public-browser acceptance is still required. An installed startup script alone is **not** a completed deployment. After successful acceptance, remove only the `startup-script` metadata key to retire the updater; its completion marker also prevents repeated work.

```bash
python deployment/cloud/prepare-startup-update.py --commit HEAD --output /path/to/startup-update.sh
gcloud compute instances add-metadata researchpilot-judges-b --project=cs6120-nlp-lab1 --zone=us-central1-b --metadata-from-file=startup-script=/path/to/startup-update.sh
```

The US-central G2 on-demand list price checked again on December 7 was **$0.853624312/hour** including L4, vCPU and RAM. Disk, static IPv4 and outbound network traffic are additional. Credits showed **$46.54 remaining** before migration. Running through December 8, 19:00 PST is estimated at **$37–39 total**, including light demo traffic and backup storage. Billing can lag; credits are not a hard spending cap. The two old instances were deleted, but their two 100 GB disks and the migration snapshot still incur storage charges. See the [budget and acceptance report](../docs/L4_MIGRATION_2026-12-07.md).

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
