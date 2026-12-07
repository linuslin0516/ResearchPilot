# ResearchPilot: one-minute bilingual script / 一分钟中英对照演讲稿

[PowerPoint](ResearchPilot_One_Minute_Bilingual.pptx) · [English guide](README.md) · [中文说明](README.zh-CN.md)

Choose one language for an approximately one-minute talk. Reading both takes about two minutes. Rehearse at your own pace; the timings are a guide.

任选一种语言讲约一分钟；中英文都读约两分钟。建议先按自己的语速练习，以下时间为参考。

## Slide 1: Theme / 主题 (0–5 s)

**中文**

ResearchPilot 回答科研问题，并提供可跳转到原文段落的引用。

**English**

ResearchPilot answers research questions with citations linked to original passages.

## Slide 2: Dataset and RAG / 数据与架构 (5–25 s)

**中文**

我们选择了 10,679 篇有全文的 AI 和 NLP 论文，以支持实验细节问答。RAG 结合语义与关键词检索，并增加方法定位和子问召回。CrossEncoder 重排最多 48 个候选，保留最多 24 块，再按 4096-token 预算装填证据。

**English**

We selected 10,679 AI and NLP papers with full text, enabling questions about experimental details. Our RAG combines semantic and keyword retrieval with method localization and sub-question recall. A cross-encoder reranks up to 48 candidates, keeps up to 24, and packs evidence within 4,096 tokens.

## Slide 3: Models and deployment / 模型与部署 (25–40 s)

**中文**

我们用 BGE 检索和重排，用四位量化的 Qwen3-8B 生成，以适应有限显存。云端方案采用 GCP L4，配合 Streamlit 界面和私有模型服务。

**English**

We use BGE for retrieval and reranking, and four-bit Qwen3-8B for generation to fit limited GPU memory. Our cloud design runs on a GCP L4, with a Streamlit interface and a private model service.

## Slide 4: Results / 测试结果 (40–60 s)

**中文**

在 50 道开发题中，Group A 将完整性从 82.56% 提升到 89.82%，全对率从 58% 提升到 66%。本地平均响应从 17.85 秒增加到 19.34 秒，主要收益是减少漏答。这些开发结果不代表未见问题上的表现。

**English**

On 50 development questions, Group A improved completeness from 82.56 to 89.82 percent and fully correct answers from 58 to 66 percent. Average local response time rose from 17.85 to 19.34 seconds. The main benefit was fewer omissions. These development results do not establish performance on unseen questions.

## Presenter context / 演讲者备注

- Results refer to the December 5 paired run on the same 50 development questions, using local RTX 3080 generation and CPU retrieval/reranking. They are not current cloud latency measurements or an unseen-test estimate.
- 结果来自 12 月 5 日同一批 50 道开发题的配对实验：本地 RTX 3080 生成，CPU 检索与重排。它们不是云端当前响应时间，也不是未见测试集的泛化估计。
- The GCP L4 deployment passed acceptance on December 5. The December 7 streaming update is staged but inactive because GPU capacity blocked startup, according to revision `6bbc5a7`. Check the latest rollout record before a live demo.
- GCP L4 部署于 12 月 5 日通过验收。按 `6bbc5a7` 记录，12 月 7 日流式更新因 GPU 容量不足暂未启用；现场演示前应确认最新上线状态。

## Sources / 来源

- Slide 1: https://github.com/linuslin0516/ResearchPilot/blob/2c5f4f9/reports/FINAL_PROJECT_REPORT.tex
- Slide 2: https://github.com/linuslin0516/ResearchPilot/blob/2c5f4f9/exploration/docs/DATA.md ; https://github.com/linuslin0516/ResearchPilot/blob/2c5f4f9/deployment/docs/ARCHITECTURE.en.md
- Slide 3: https://github.com/linuslin0516/ResearchPilot/blob/6bbc5a7/deployment/cloud/README.md ; https://github.com/linuslin0516/ResearchPilot/blob/6bbc5a7/deployment/docs/STREAMING_VALIDATION_2026-12-07.md
- Slide 4: https://github.com/linuslin0516/ResearchPilot/blob/2c5f4f9/reports/TEST_REPORT.en.md, section 1. December 5 paired run, local RTX 3080 generation with CPU retrieval/reranking, same 50 development questions and 182 scoring points. No independent human blind review.
