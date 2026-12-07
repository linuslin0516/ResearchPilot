# RAG process and streaming update — December 7, 2026

**Current status:** the update is now live on the replacement `researchpilot-judges-b` in `us-central1-b`, at the original public URL. Cloud image, assets, real SSE requests and public-browser citations passed acceptance. The old instances were deleted at the user's request; their disks were retained. See [migration and current operation](L4_MIGRATION_2026-12-07.md). The staging/capacity notes below are historical.

## Implementation

Based on Michael `2c5f4f9`. Group A retrieval/selection, the generation prompt, Qwen3-8B Q4_K_M, original 384 indexes and budgets remain unchanged. Additive trace records retain each candidate's identity, original text, recall routes, fusion score, exact reranker query, cross-encoder score, score rank and final selection order. The packer retains exclusions and all evidence actually sent, not just the evidence cited in the answer.

The English frontend reports actual stage transitions and streams model SSE content. Partial text is provisional. Successful completion requires the stream terminator, `finish_reason=stop`, nonempty output and known citation IDs. Interrupted, truncated and invalid-citation answers are cleared. Only completed answers receive clickable citation anchors. The 4,096 evidence / 8,192 context / 1,024 answer limits and 128-token margin still apply. SSE changes delivery, not retrieval latency. This is an observable execution trace, not generated model reasoning or semantic proof.

## Local validation

- All 13 unit/UI tests passed, including stream fragments/Unicode, interruption/truncation, invalid IDs, budget exclusions, context pruning, recalled-to-selected identity alignment, completed trace rendering and failed-draft cleanup.
- All seven corpus asset SHA256 checks passed: 10,679 papers, 10,679 abstract vectors and 419,133 body vectors. The existing CPU BGE/reranker cache was used offline; Qwen ran on the local RTX 3080.
- Real CLI questions ran through full retrieval and Qwen SSE, with every sent block checked against the original indexed text and every cited ID checked against the sent blocks. No mocked generation replaced these checks.

| Real question | Recall → selected → sent | First content from request start | Complete request | Stream fragments |
|---|---|---:|---:|---:|
| How does BERT choose masked token positions, and how are the selected tokens replaced? | 48 → 24 → 16 | 23.80 s | 25.20 s | 138 |
| What is ResearchPilot's exact production cost per question in December 2026? | 48 → 24 → 11 | 16.31 s | 16.42 s | 10 |

Retriever construction took 7.72 s separately and is excluded from these CLI timings. First content after starting the model API call was 1.30 / 1.33 s; retrieval and evidence assembly precede it. These are local RTX 3080 measurements, not GCP L4 measurements or a controlled benchmark. The unsupported cost question returned exactly “The available evidence is insufficient to answer this question.” The BERT answer included 15% and 80/10/10; full semantic correctness across arbitrary questions is not established by citation-integrity checks.

A real browser question, “In LoRA, which parameters remain frozen and which parameters are trained?”, completed in 35.87 s including initialization/wait (23.07 s retrieval; 4.22 s generation/packing). The page displayed 48 → 24 → 14 → 4 cited blocks, 4,079 evidence tokens and 4,192 complete-prompt tokens. The live reranking panel, all three process tabs, original chunk inspection, sent-evidence panel and `[E6]` navigation to `#source-E6` were observed. Evidence E6 was original LoRA `2106.09685#1`, supporting frozen pretrained weights and trained low-rank matrices. JSON serialization and the download control were exercised by UI tests; the browser automation download operation did not return a completed file, so a browser-to-disk download is not claimed as verified.

Raw local requests/results: `gcp-runtime/streaming-local-2026-12-07.json` outside Git. This includes genuine SSE fragments and sent model payloads; no credentials or weights are committed.

## Cloud rollout status

Three attempts to start the existing `researchpilot-judges` VM in `us-central1-c`, including the user's deployment retry, returned `ZONE_RESOURCE_POOL_EXHAUSTED_WITH_DETAILS` for L4. The stopped VM has not been updated: the public URL does not yet serve this frontend revision. The original IP, TLS, private model endpoint and manual start/stop arrangement remain unchanged. Deploy this commit when zonal capacity is available, then rebuild the existing app image and run `scripts/check_streaming.py` inside the container before public-page acceptance. No extra VM, reservation or new IAM access was created to work around the shortage.

### Subsequent staging on the original L4

The user requested retaining the original L4. Two further start attempts also failed for zonal capacity. Application commit `6bc77ab` is pushed to Michael. A one-time startup updater with release commit `8544dda95720d33bba8e3a43e46358c4014b3f82` was installed on **the existing VM**, and its 75,777-byte content was read back and compared exactly. Bundle SHA256: `0f4d16b19c101018b83078d2815e1b0e4d57b3d196cb69eb051ddbd76ed5d191`. Existing SSH and access metadata were preserved. No new host or IAM permission was added.

This is **staged, not activated**. It neither schedules a start nor reserves an L4. The next successful manual start will build and preflight the release, run genuine streaming requests, and activate it if checks pass. The updater retains the previous image and restores it if activation fails. See [cloud update instructions](../cloud/README.md#stage-an-update-while-the-existing-l4-is-stopped). GPU execution, image build and public-browser acceptance of this revision remain pending. The unchanged four-hour maximum runtime still applies. The temporary local Qwen and frontend used for acceptance were stopped.
