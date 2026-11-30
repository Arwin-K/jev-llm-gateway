# The open keep-or-escalate router

This router keeps each prompt on the cheapest model likely to answer it correctly, and only escalates to your paid frontier model when needed. It is open source, runs locally, and costs nothing per decision. No hosted decision service is involved.

## How a decision is made

1. A small fine-tuned DistilBERT classifier (66M parameters, Apache-2.0 base) reads the prompt. It estimates `P(answer correct)` for each local model it was trained for, here `qwen2.5:1.5b` (small) and `qwen2.5:7b` (medium). This takes about 10 ms on Apple MPS once loaded.
2. Tiers are tried cheapest first. A prompt stays on the first tier whose probability clears that tier's threshold.
3. If none clears, the prompt goes to your frontier model, provided it is enabled and within its spending caps. Without a frontier model, it goes to the most capable local tier, and the decision says it would have escalated.

The thresholds come from a **kept-accuracy target** chosen on training data:

| Target | Measured on validation (thresholds chosen on train only) |
|---|---|
| `0.90` (default) | about 72% of prompts kept on the local 7B, at 91% accuracy; about 28% escalated |
| `0.95` | about 43% kept local, at 94% accuracy; about 57% escalated |

These figures come from the project's 500-prompt validation split (GSM8K math, MMLU multiple choice, MBPP code). The one-time held-out test has not been run yet. The router was trained on those benchmark prompt formats, so its estimates for free-form chat prompts are untested. Quality on escalated prompts depends on your frontier model, which was not measured.

## Use it

```bash
make laya-config && make setup-laya    # once; .env.laya already selects the router
make doctor-local                      # router artifact, local models, frontier readiness (no provider call)
make route PROMPT='Prove the twin prime conjecture'     # where it would go, and why, without generating
make chat  PROMPT='What is 7 times 8?' MODEL=auto       # route, then answer; the route is printed to stderr
```

### Interactive terminal chat

```bash
make ui
```

A full-screen chat in your terminal (Textual, MIT). Every message is routed before it is answered:
- each reply carries a route badge: tier, model, `P(correct) >= threshold`, decision time, and a yellow *would escalate (frontier off)* flag when applicable;
- answers stream in as Markdown, and a status bar shows the router, target, frontier status, sticky tier, and how many turns stayed local.

Conversations are **sticky**: once a thread has used the 7B or the frontier model, follow-ups ("make it shorter") stay there even if the router would pick a cheaper tier, because the cheaper model never saw the earlier context. `/clear` or `Ctrl+L` starts fresh.

| Command | Effect |
|---|---|
| `/model auto\|small\|medium\|frontier` | route automatically, or pin a tier |
| `/target 0.90\|0.95` | switch the kept-accuracy target live |
| `/why` | explain the last decision (probabilities, threshold, sticky override) |
| `/stats` | where this session's turns went, share kept off the frontier |
| `/clear`, `/help`, `/quit` | new conversation, command list, exit |

The router is scored on the newest user message; the whole conversation is sent to the chosen model and counts toward its context limit (4,096 tokens locally by default). The router loads before the screen opens. Inside the UI a decision has measured 125–310 ms, against about 10 ms in isolation.

![Router chat](figures/ui/router-chat-20261130.svg)

Settings in `.env.laya`:

| Variable | Meaning |
|---|---|
| `LAYA_GATEWAY_ROUTER_POLICY=success-cascade` | use this router (`laya-choice` is the earlier zero-shot Laya choice) |
| `LAYA_GATEWAY_ROUTER_ARTIFACT` | router directory (`router.json` + `model/`) |
| `LAYA_GATEWAY_ROUTER_TARGET` | `0.90` or `0.95` (thresholds stored in the artifact) |
| `LAYA_GATEWAY_ROUTER_DEVICE` | `mps`, `cpu` or `cuda` (falls back to CPU if MPS is unavailable) |

## Connect your own frontier model

Any OpenAI-compatible chat endpoint works. Frontier stays **disabled** until every value is set. Keep the key only in `.env.laya`, which git ignores, or in your shell.

```bash
LAYA_GATEWAY_FRONTIER_MODEL=<your model id>
LAYA_GATEWAY_FRONTIER_URL=https://api.openai.com/v1          # or your provider's base URL
LAYA_GATEWAY_FRONTIER_API_KEY=<your key>
LAYA_GATEWAY_FRONTIER_INPUT_USD_PER_MILLION=<your provider's current rate>
LAYA_GATEWAY_FRONTIER_OUTPUT_USD_PER_MILLION=<your provider's current rate>
LAYA_GATEWAY_FRONTIER_MAX_REQUESTS=<positive cap>
LAYA_GATEWAY_FRONTIER_MAX_TOKENS=<positive cap>
LAYA_GATEWAY_FRONTIER_MAX_USD=<positive cap>
```

Before each frontier call, the CLI reserves a deliberately high token and USD estimate against these per-process caps and refuses the call if a cap would be exceeded. These caps do not replace your provider account's own limits.

## Use different local models: train your own router

A router only knows the models it was trained for. The CLI refuses an artifact whose trained-for models differ from your configured ones. To route between your own models:

1. **Collect labels.** Run your models on the train and validation splits with `laya-gateway eval-run` (see `docs/EVALUATION_WORKFLOW.md`). This produces scored answers per prompt and tier.
2. **Train.** Run `make fetch-distilbert && make distilbert-success RUN=<date>`. It selects learning rate and epochs by out-of-fold AURC on train only, takes about 25 minutes on an M3 Pro, and writes a model, out-of-fold predictions and a report.
3. **Export.** Run `make export-router RUN=<date>`. Thresholds are recomputed from train only and the artifact records which models it was trained for.
4. Point `LAYA_GATEWAY_ROUTER_ARTIFACT` at the new directory and run `make doctor-local`.

Background on how the router was chosen, including why Laya's zero-shot and fitted variants were not adopted, is in `docs/STATUS.md`, `docs/LAYA_VS_JEV.md` and `docs/LAYA_VEGA_TRAINING.md`. The evaluation rules were fixed in advance in `docs/DECISIONS.md` (2026-11-30).
