[English](VALIDATION.md) | [简体中文](VALIDATION.zh-CN.md)

# GCP acceptance — December 5, 2026

Historical initial acceptance. The current replacement VM, streaming frontend, continuous operation and old-instance removal are documented in [December 7 migration acceptance](../docs/L4_MIGRATION_2026-12-07.md).

Application revision: `c360f4dcedf93cb6d69c3b783eb9ee1692916f4f` on Michael. Cloud integration adds host/service configuration without changing the Group A retrieval, prompt or frontend code. Host: `researchpilot-judges`, `us-central1-c`, `g2-standard-8`, NVIDIA L4.

## Passed infrastructure and integration checks

- Built the actual Docker image on GCP, including CPU PyTorch and all pinned application dependencies. Captured image manifest: `sha256:7bbe3505675f4b72a177826033fc1c95242296bd92abe9a93aeab8487523d7d3`.
- Actual container asset preflight passed: 10,679 papers, 10,679 abstract vectors, 419,133 body vectors, 768 dimensions. All seven original Group A hashes matched `configs/assets.json`; no titlefix/192 substitution.
- All five UI examples filled the form correctly in Streamlit AppTest. Six existing application tests passed inside the cloud runtime (tests mounted read-only separately; fixture tests are distinct from the real checks below).
- Actual model file SHA256 was measured locally and in GCP and matched `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785`.
- Real llama.cpp health, model alias, template application and tokenizer checks passed from the application container. Model runs on L4; observed loaded GPU memory was 5,864–5,878 MiB. Native server generation logs showed about 43 tokens/s for the measured short answers; this is not whole-RAG throughput.
- Public HTTPS health endpoint returned 200 without any credentials from the local machine outside GCP. The browser opened the public English page without an application login and submitted two new questions.
- BERT answer citation `[E11]` navigated to `#source-E11`. Its Open paper link opened the matching ACL paper, **Should You Mask 15% in Masked Language Modeling?** The other citation opened the matching **PMI-Masking** paper on Semantic Scholar through its CorpusID redirect.
- A real VM reset was performed. Docker, Nginx and Qwen restarted automatically. Qwen briefly returned 503 while loading, then passed container API preflight. A subsequent public-page LoRA question returned a real answer and citations.
- Only web ports 80/443 are public. Qwen port 8000 and Streamlit port 8501 listen on loopback. The VM has no service account. No model/GitHub tokens were used in the runtime.

## Actual requests and measured latency

| Request | Surface | End-to-end time | Retrieval | Generation + packing | Outcome |
|---|---|---:|---:|---:|---|
| How does CLIP convert image classification into a zero-shot prediction problem, and what text prompt does the paper use for class labels? | Real container CLI | 42.47 s | 35.19 s | 7.29 s | Answer with four citations; semantic attribution caveat below |
| What is ResearchPilot's exact production cost per question in December 2026? | Real container CLI | 17.19 s | 14.74 s | 2.45 s | Correctly said available evidence is insufficient |
| How does BERT pre-training choose masked token positions, and what replacements are made for those selected tokens? | Public HTTPS browser | 39.52 s | 26.53 s | 5.29 s | Correct 15% and 80/10/10 explanation, supported by displayed review passages |
| In LoRA, which model weights stay frozen, and what parameters are trained during adaptation? | Public HTTPS browser after VM reset | 48.54 s | 29.78 s | 3.59 s | Correct frozen pretrained weights and trainable A/B low-rank matrices |

Browser totals include resource initialization/wait, unlike the CLI totals, which begin after retriever construction. Do not compare these as warmed benchmarks. Each request was generated live; no cached answer or mock API substituted for Qwen. The CLI CLIP call used 4,219 prompt tokens and 227 output tokens; the insufficient-evidence call used 4,081 and 11. Browser evidence budgets used 4,058 and 4,081 of the 4,096 allowed tokens.

The main observed latency is CPU retrieval/reranking, not Qwen generation. The application retains the accepted CPU settings and Group A algorithm. No unrequested algorithm change or GPU reranker migration was made for these timings. High concurrency and a five-second end-to-end target were not validated.

## Citation integrity versus semantic support

The CLI acceptance script retained actual sent messages and verified every cited text exactly against the corresponding indexed paper/chunk. All four CLIP citation integrity checks passed. Human review found that the central zero-shot explanation is supported by original CLIP chunk `2103.00020#17`. However, the answer's fine-grained prompt example cites `s2:252907242#28`, whose authors describe their own experiments and explicitly distinguish their prompts from the original CLIP paper. That example cannot strictly establish the original CLIP paper's prompt settings. **This is a remaining answer-quality limitation, not a fully supported attribution.**

The BERT browser answer was supported by the displayed PMI-Masking review and 80/10/10 discussion. The LoRA answer was supported by the original LoRA introduction and the other displayed review passages. These checks do not establish correctness for arbitrary future questions.

## Resource measurements

After a live page request: whole-host RAM used about **5.5 GiB**, application container about **2.42 GiB**, Qwen GPU memory about **5.74 GiB**. These are separate memory pools and point-in-time measurements, not stress-test peaks.

Observed disk usage: `/opt/researchpilot` about 7.4 GiB (including model, indexes and runtime archives), `/var/lib/docker` about 3.4 GiB (including the 1.5 GiB retrieval-model cache), `/var/lib/containerd` about 4.2 GiB (container image storage). Thus application/runtime/container storage is roughly **15 GiB** at acceptance, including retained build/download artifacts. The complete 100 GB boot disk, including Ubuntu/CUDA and temporary uploads, used about **32 GiB**, with about 64 GiB available. The model alone is 5,027,783,488 bytes and required corpus assets are 901,460,108 bytes.

## Limits and operations

The demo depends on this VM being started. The user declined new IAM permissions and chose manual start/stop; no automatic presentation schedule was installed. The existing four-hour maximum run duration remains a safety stop. Start around 14:30 PST for the December 7, 15:00–18:00 presentation and warm the page. Stop after the presentation.

Future GPU stock is not guaranteed: the old Europe L4 VM and a first US zone attempt were unavailable. US-central1-c succeeded, and reset recovery passed. An owned domain, multi-user load testing, long-term availability/SLA and systematic semantic evaluation remain outside this demo acceptance. The free sslip.io DNS name is suitable for this temporary demo but is an additional external DNS dependency.

Raw evidence is retained outside Git on the local deployment workspace (`gcp-runtime/acceptance.json`, `cloud-assets-check.json`, runtime/build logs) and on the VM (`/opt/researchpilot/reports/acceptance.json`). It includes the actual sent evidence and responses. Credentials and model/index binaries are not committed.
