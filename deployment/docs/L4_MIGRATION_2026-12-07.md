# L4 migration and continuous demo operation — December 7, 2026

The original `us-central1-c` L4 could not start because of zonal capacity. The replacement `researchpilot-judges-b` successfully started in **us-central1-b** from a snapshot of the stopped original boot disk. This changes the availability zone within the same region, allowing the existing regional static IP and HTTPS hostname to be retained.

## Configuration

- Project: `cs6120-nlp-lab1`; VM: `researchpilot-judges-b`; zone: `us-central1-b`.
- Standard on-demand `g2-standard-8`: one NVIDIA L4, 8 vCPUs, 32 GiB RAM, 100 GB balanced persistent boot disk.
- Qwen3-8B Q4_K_M, llama.cpp b12977, context 8,192, generation maximum 1,024, evidence budget 4,096, temperature 0.2. Retrieval and reranking run on CPU with four threads.
- Group A remains the default. The updated English interface displays actual recall/rerank/prompt evidence and streams real Qwen content.
- Application release: `8544dda95720d33bba8e3a43e46358c4014b3f82`, containing frontend implementation `6bc77ab`.
- Qwen binds to `127.0.0.1:8000`, Streamlit to `127.0.0.1:8501`; Nginx provides public HTTPS. No service account or new IAM role was added.
- The user requested continuous operation after deployment. The replacement has **no maximum runtime or scheduled stop**. It uses STANDARD provisioning and automatic restart on host failure; this is not a guarantee against infrastructure outages.
- After acceptance, the user requested removal of the old instances. Both `researchpilot-judges` in `us-central1-c` and `researchpilot-l4` in `europe-west4-c` were deleted with `--keep-disks=all`. Their two 100 GB disks and migration snapshot `researchpilot-judges-migrate-20261207` remain as recovery backups and still incur storage charges. Only the new VM remains; global GPU quota is one.

## Budget and manual operation

The Billing Credits page showed **$46.54 remaining** at approximately December 7, 01:43 PST. Through **December 8, 2026, 19:00 PST**, approximately 41 hours at the US-central G2 list price of **$0.853624312/hour** is about **$35** in VM charges. Allow roughly **$37–39 total** including retained disks, snapshot, external IP and light demo traffic. This is an estimate, not a spending cap; billing can lag, unrelated billing-account usage and heavy outbound traffic can reduce the margin.

No automatic stop was added. The user should request a stop after use; leaving the VM running beyond the estimated horizon continues spending credits. Stopping preserves the boot disk but releases GPU capacity, so a subsequent start can fail for lack of stock.

```bash
gcloud compute instances describe researchpilot-judges-b --project=cs6120-nlp-lab1 --zone=us-central1-b --format='value(status)'
gcloud compute instances stop researchpilot-judges-b --project=cs6120-nlp-lab1 --zone=us-central1-b
gcloud compute instances start researchpilot-judges-b --project=cs6120-nlp-lab1 --zone=us-central1-b
```

The previous four-hour limit belonged to the now-deleted original VM. Do not use the old VM name when operating the replacement.

## Acceptance

The public URL remains **https://researchpilot-34-71-254-105.sslip.io/**. The regional static address was transferred to the new VM after its checks passed; TLS and the original hostname were retained. Public HTTPS returned 200. No application login or local service was used for browser acceptance.

- New image built successfully (`05f328fbd19b`); all seven original asset SHA256 checks passed inside it: 10,679 papers, 10,679 abstract vectors, 419,133 body vectors.
- Real Qwen health and alias checks passed; `nvidia-smi` showed the llama.cpp process on the L4 using approximately 5.7 GiB VRAM.
- Two real CLI RAG requests streamed from Qwen. Every sent evidence block matched the indexed text and a selected candidate; every cited ID belonged to the actual model request.

| Question | Recall → selected → sent | First streamed content | Complete request | SSE fragments |
|---|---|---:|---:|---:|
| How does BERT choose masked token positions, and how are the selected tokens replaced? | 48 → 24 → 16 | 31.21 s | 33.66 s | 105 |
| What is ResearchPilot's exact production cost per question in December 2026? | 48 → 24 → 11 | 17.47 s | 17.71 s | 10 |

Retriever initialization took 8.31 s separately. BERT retrieval took 29.11 s (recall 9.60, rerank 19.51), generation plus packing 4.55 s; the insufficient-evidence question took 15.23 s retrieval and 2.48 s generation plus packing. These are sequential smoke measurements with different cache conditions, not a controlled benchmark. The unsupported cost question returned exactly “The available evidence is insufficient to answer this question.”

Manual source review: BERT's 15% and 80/10/10 claims are present in E4 (PMI-MASKING) and E5 (SpanBERT). Its added static-masking sentence paraphrases E1 (TOD-BERT), a secondary description of BERT; this should not be treated as a complete account of all BERT preprocessing variants. Source-ID validation alone does not establish semantic correctness.

The public browser question “In LoRA, which parameters remain frozen and which parameters are trained?” showed real recall, reranking and a partially streamed answer before completion. It completed in **39.51 s including initialization/wait**, with 25.77 s retrieval and 6.02 s generation plus packing. The process panel showed **48 → 24 → 14 → 2 cited blocks**, **4,079 evidence tokens** and **4,192 complete-prompt tokens**. All three process tabs were inspected. Clicking `[E1]` navigated to `#source-E1`; its DyLoRA passage explicitly supports frozen pretrained weights and trained low-rank matrices. “Open paper” opened the matching [ACL paper page](https://aclanthology.org/2023.eacl-main.239/). E2 from LoRA supports the efficiency claim.

The new container is healthy; Qwen, Docker and Nginx are enabled at boot. The one-time updater metadata was removed after success. The replacement was left running as requested, without another stop/start cycle that could release the allocated GPU. A fresh restart cycle, sustained multi-user load and browser-to-disk JSON download were not tested in this migration.

Local raw artifacts, outside Git: `gcp-runtime/streaming-gcp-2026-12-07.json` (requests, responses, streamed fragments and sent evidence), `gcp-runtime/streaming-gcp-update-2026-12-07.log` (build and acceptance terminal log), and `gcp-runtime/migration-budget-2026-12-07.json` (budget observation). Cloud report: `/opt/researchpilot/releases/8544dda95720d33bba8e3a43e46358c4014b3f82/reports/streaming.json`.

Official references: [G2 pricing](https://cloud.google.com/products/compute/pricing/accelerator-optimized), [VM stop/start behavior](https://docs.cloud.google.com/compute/docs/instances/stop-start-instance).
