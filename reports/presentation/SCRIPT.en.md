# ResearchPilot: one-minute English script

[English PowerPoint](ResearchPilot_One_Minute_English.pptx)

Approximately 137 words. Aim for about one minute and rehearse at your own pace.

## Slide 1: Theme (0–5 seconds)

ResearchPilot answers research questions with citations linked to original passages.

## Slide 2: Dataset and RAG architecture (5–25 seconds)

We selected 10,679 AI and NLP papers with full text, enabling questions about experimental details. Our RAG combines semantic and keyword retrieval with method localization and sub-question recall. A cross-encoder reranks up to 48 candidates, keeps up to 24, and packs evidence within 4,096 tokens.

## Slide 3: Models and deployment (25–40 seconds)

We use BGE for retrieval and reranking, and four-bit Qwen3-8B for generation to fit limited GPU memory. Our cloud design runs on a GCP L4, with a Streamlit interface and a private model service.

## Slide 4: Results (40–60 seconds)

On 50 development questions, Group A improved completeness from 82.56 to 89.82 percent and fully correct answers from 58 to 66 percent. Average local response time rose from 17.85 to 19.34 seconds. The main benefit was fewer omissions. These development results do not establish performance on unseen questions.

## Presenter context

The results come from the December 5 local RTX 3080 paired run on 50 development questions, with CPU retrieval and reranking. They do not measure current cloud latency or unseen-test performance.

The December 7 migration report at revision `8443861` records successful public streaming acceptance on a replacement GCP L4 in `us-central1-b`. This supersedes the capacity-blocked status in the earlier bilingual presentation notes.

## Sources

- [Final project report](../FINAL_PROJECT_REPORT.tex)
- [Data selection](../../exploration/docs/DATA.md)
- [Architecture](../../deployment/docs/ARCHITECTURE.en.md)
- [Paired evaluation](../TEST_REPORT.en.md)
- [December 7 L4 migration acceptance](../../deployment/docs/L4_MIGRATION_2026-12-07.md)
