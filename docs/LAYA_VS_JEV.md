# Is Laya an effective substitute for Jev? — 2026-11-29 America/Toronto

## Short answer

Laya is a substitute for Jev's **interface**, not, on present evidence, for its **decision quality** on this project's task without adaptation.

- Interface: Laya speaks the same System One question types (choice, score, noul) and, through `laya-serve`, the same `POST /v1/systemone` wire format. It runs locally under Apache-2.0 with no charge. On this Mac it decided in about 85 ms (one choice question) or 177 ms (two noul questions) on MPS.
- Quality, measured here: the pinned `typed-decisions` checkpoint (Laya 0.5.2, classic encoder, `vega=False`) gave no routing signal on 2,000 project prompts. Its choice question behaved as always-medium, and its success questions ranked the tiers backwards and were worse calibrated than a constant base rate. See `evidence/day12/laya-choice-routing-audit-20261129.json` and `evidence/day12/laya-success-probe-audit-20261129.json`.
- Quality, published by Laya's authors: the base checkpoints are below the majority-class baseline on their own typed-decisions benchmark, and "all of the capability on this benchmark comes from fine-tuning". Jev 1.13 is listed at 0.727 accuracy there, which only the fine-tuned Laya checkpoint matches (0.766), on that benchmark's own training distribution.
- Jev on this task: **unknown**. Jev was never run in this project (no credentials, model, rates, or caps were configured), so no head-to-head result exists.

## What the sources say

All figures below are as published, not reproduced here unless stated.

**Laya repository** (README at "What's new in 0.5.7" and `BENCHMARKS.md`, read 2026-11-29):
- Base checkpoints on Laya's typed-decisions benchmark (400 cases, 2,000 decisions, four workflows, dataset not public): `laya` 0.362 and `laya-multilingual` 0.352 accuracy, against majority class 0.461 and random 0.318. Fine-tuned `laya-typed-decisions` reaches 0.766 (ECE 0.213), which the file says has "no committed result file behind them yet". Jev 1.13 is 0.727 (ECE 0.144), marked "third-party published, never measured here — no TypeSafe API access".
- Its stated limits include "Near chance on typed-decisions zero-shot" and "Both ship over-confident". The README describes Laya as "a fast base to specialise, not a zero-shot decision engine" (from the extracted summary, not verbatim text).
- The checkpoint used here was fine-tuned for agent-trace observability, customer service, invoice processing and security incidents. Predicting whether a 1.5B/7B model will answer a math, multiple-choice or code prompt correctly is outside that domain.
- Newer releases (0.5.x) default to a "vega" engine: a frozen Qwen3.5 0.8B or 4B reader with a small decision layer that learns from labeled examples. The README's headline table (4B reader) reports 73.7% / ECE 0.031 on typed-decisions after 1,200 rows, against Jev 1.14 at 74.7% / ECE 0.047. On banking77 it reports 87.5% after 4,928 rows, against Jev 79.4% as shipped and 85.7% with examples. This project's runtime explicitly disables vega, so that engine has not been tested here.
- Laya's own "model routing (domain)" application, held out, scored 0.639–0.659. That task classifies prompt domain, not answer difficulty.
- Fine-tuning: `laya.train` (`TrainConfig`, `finetune`), with a Kaggle 2×T4 notebook and an Apple Silicon MPS script. The upstream run used about 30k questions and took roughly 4–5 h for 4 epochs on 2×T4 (extracted summary; data format unconfirmed).

**Jev documentation on OpenRouter**, TypeSafe-maintained (`typesafe/jev-1.14`, read 2026-11-29):
- Hosted only; no weights, licence or parameter count disclosed. 262,144-token context. Requests over about 32,000 bytes use a slower, less accurate long-context mode.
- Open access through an OpenRouter key, no waitlist. Listed price $0.042 per 1M input tokens, output free.
- No fine-tuning or few-shot adaptation is documented. Customization is through question instructions and criteria, plus caller-side thresholds from "a small labeled sample". The guide warns that probabilities differ between models, so thresholds must be re-picked per model.
- No benchmark, latency, or ECE figure appears on the pages read.

**Community index** (`AnotiaWang/awesome-decision-models`, CC0, read partially: first ~40k of ~100k characters verbatim, the rest summarized):
- It lists independent Laya-vs-Jev evaluations (S1CogBench; Decision Models as Guardrails; Evaluating System One Models for Agent Security Decisions; a pentest case study), but the index shows no numbers. The one stated finding is "good aggregate calibration can hide confident failures".
- Many open-weight decision models exist, with self-reported Jev comparisons only. Examples: Strands Decider 2B (Qwen3.5-2B base; this repo already has an adapter), Standard One 3B/8B, Kev 0.8B/4B/9B, Phocinae 144M, GLiNER2.5-Decide, Decision 2.0 0.6B–27B, and 27B-class models (Clef, pplx-decider, JEV-27B). WebJev and StartLux-Decision already include Qwen3.5-35B-A3B-based decision models.

## Implications for this project

1. Treating Laya's off-the-shelf output as a Jev replacement for routing is not supported. Both the vendor's zero-shot numbers and this project's measurements point the same way.
2. The tested Laya path is the weakest one Laya offers. Two untested Laya paths are adaptive: fine-tuning on this project's 1,500 train outcomes, and the vega example-learning engine in a newer release. Either needs a version or config change and validation-only evaluation.
3. A real Jev comparison would be cheap but is paid and external. The four Laya runs above used about 1.85M input tokens by Laya's tokenizer; at the listed price that is on the order of $0.10 (Jev's tokenizer will differ). It would send public benchmark prompts to TypeSafe through OpenRouter. It also conflicts with the current project instruction to remove active Jev provider integration, so it needs an explicit user decision and positive caps.
4. Other open-weight decision models, including the already-integrated Strands Decider, are lower-effort comparisons than building a new pruned model.

**Follow-up, 2026-11-30.** Laya 0.5.7's open `fit` (vegaml, Apache-2.0; per-question logistic heads over a frozen Qwen3.5-0.8B reader) was trained on 1,498 train outcomes and scored on validation. The zero-shot engine had no signal (AUC 0.49/0.50). The fitted heads reached small-success AUC 0.694 (0.643–0.739) and medium-success AUC 0.763 (0.704–0.819), versus 0.49 for prompt length, and beat a same-share random router at every share. Laya's open adaptation path therefore works on this task, though the gain is modest. vegaml's commercial continuous learning was not used. See `evidence/day13/laya-vega-fitted-audit-20261130.json`.

## Sources

Read:
- https://github.com/NandhaKishorM/laya (README; partly from an extracted summary, as noted)
- https://github.com/NandhaKishorM/laya/blob/main/BENCHMARKS.md
- https://openrouter.ai/docs/guides/community/jev
- https://openrouter.ai/typesafe/jev-1.14
- https://github.com/AnotiaWang/awesome-decision-models (partial, as noted)
- Earlier review: `evidence/day10/laya-source-review-20261122.txt`

Attempted, not usable:
- https://www.marktechpost.com/2026/09/19/typesafe-ai-releases-jev/ (HTTP 403)
- https://bugtraqsolutions.com/en/news/2026-10-05-laya-convai-analisis-tecnico (title only; body not rendered)
- https://github.com/NandhaKishorM/laya/blob/main/notebooks/laya_finetune_typed_decisions_2xT4_kaggle.ipynb (no cells rendered)

Seen only in search-result snippets, not opened, and not relied on: vendor and blog pages (laya.convaiinnovations.com, innfactory.ai, eesel.ai, systemonemodels.org, apimodels.app, jevmodel.org, datacamp.com, sanity.io). Their pricing figures conflict ($0.042 vs $0.05 per 1M input tokens).
