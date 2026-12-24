# News Filter Agent - Evaluation Report

- **Model:** `gpt-4.1-nano`
- **Relevance threshold:** 6
- **Dataset:** `data\evaluation\golden_dataset.json` (v2.0)
- **Evaluated at:** 2026-10-20T12:45:10

## Overall Metrics

| Metric | Value |
|--------|-------|
| Accuracy | 96.7% (29/30) |
| Precision | 100.0% |
| Recall | 93.8% |
| F1 score | 0.968 |
| Score MAE (0-10) | 0.60 |
| LLM errors | 0 |

### Confusion matrix

| | Predicted relevant | Predicted not relevant |
|-|-|-|
| **Actually relevant** | 15 (TP) | 1 (FN) |
| **Actually not relevant** | 0 (FP) | 14 (TN) |

### Accuracy by difficulty

- **easy:** 100.0%
- **hard:** 75.0%
- **medium:** 100.0%

## Misclassified (1)

### [13] Publish fake stats, get cited in LLMs

- False negative — expected score 6, got 2
- Reasoning: No clear connection to AI/ML topics.

## All Results

| # | Title | Expected | Predicted | Score | |
|-|-|-|-|-|-|
| 1 | GPT-4 Released by OpenAI | relevant | relevant | 10 | ✅ |
| 2 | New JavaScript Framework Released | — | — | 1 | ✅ |
| 3 | Machine Learning in Healthcare Breakthrough | relevant | relevant | 9 | ✅ |
| 4 | Docker 25 Released | — | — | 1 | ✅ |
| 5 | Stable Diffusion 3.0 Improves Image Generation | relevant | relevant | 8 | ✅ |
| 6 | PostgreSQL 16 Features | — | — | 1 | ✅ |
| 7 | Neural Network Optimizes Traffic Flow | relevant | relevant | 7 | ✅ |
| 8 | Recipe for Perfect Pizza Dough | — | — | 1 | ✅ |
| 9 | Transformer Architecture Explained | relevant | relevant | 9 | ✅ |
| 10 | AI Ethics Guidelines Published | relevant | relevant | 8 | ✅ |
| 11 | DeepSeek just open-sourced its inference engine | relevant | relevant | 8 | ✅ |
| 12 | Voxtral 3 | relevant | relevant | 8 | ✅ |
| 13 | Publish fake stats, get cited in LLMs | relevant | — | 2 | ❌ |
| 14 | vllm-project/vllm | relevant | relevant | 8 | ✅ |
| 15 | msitarzewski/agency-agents | relevant | relevant | 8 | ✅ |
| 16 | EMudhra Intermediate CA Compromise | — | — | 1 | ✅ |
| 17 | Facebook now charging to post more than 2 links a month | — | — | 1 | ✅ |
| 18 | Tsrs: A Port of TypeScript to Rust | — | — | 1 | ✅ |
| 19 | Triplet of 'ghostly' galaxies hints at what dark matter is and isn't | — | — | 2 | ✅ |
| 20 | How I got over 300 Tor exit nodes removed | — | — | 1 | ✅ |
| 21 | EU AI Act obligations for general-purpose models take effect | relevant | relevant | 8 | ✅ |
| 22 | Nvidia unveils new GPU built for training trillion-parameter models | relevant | relevant | 8 | ✅ |
| 23 | Email client adds on-device AI to draft replies | relevant | relevant | 7 | ✅ |
| 24 | Reinforcement learning agent sets new speedrun record | relevant | relevant | 8 | ✅ |
| 25 | Researchers find a cheaper way to fine-tune small language models | relevant | relevant | 8 | ✅ |
| 26 | Kubernetes 1.32 improves autoscaling | — | — | 1 | ✅ |
| 27 | Rust compiler gets 20% faster thanks to new incremental caching | — | — | 1 | ✅ |
| 28 | Show HN: A spreadsheet for tracking my Spanish vocabulary | — | — | 1 | ✅ |
| 29 | AI (artificial insemination) adoption grows among dairy farmers | — | — | 1 | ✅ |
| 30 | Logistics startup raises $20M for its 'AI-ready' routing platform | — | — | 2 | ✅ |

_LLM calls: 30 · tokens: 14702 in / 1163 out_
