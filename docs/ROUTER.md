# The open keep-or-escalate router

This router keeps each prompt on the cheapest model likely to answer it correctly, and only escalates to your paid frontier model when needed. It is open source, runs locally, and costs nothing per decision. No hosted decision service is involved.

## How a decision is made

1. A small fine-tuned DistilBERT classifier (66M parameters, Apache-2.0 base) reads the prompt. It estimates `P(answer correct)` for each local model it was trained for, here `qwen2.5:1.5b` (small) and `qwen2.5:7b` (medium). This takes about 10 ms on Apple MPS once loaded.
2. Tiers are tried cheapest first. A prompt stays on the first tier whose probability clears that tier's threshold.
3. If none clears, the prompt goes to your frontier model, provided it is enabled and within its spending caps. Without a frontier model, it goes to the most capable local tier, and the decision says it would have escalated.

The thresholds come from a **kept-accuracy target** chosen on training data. The default artifact is `runs/success-router-everyday-20261130`. It was trained on 1,498 benchmark prompts (GSM8K math, MMLU multiple choice, MBPP code) plus 849 everyday chat prompts graded by `phi4:14b` (`docs/EVERYDAY_ROUTER_DATA.md`). Its thresholds were chosen on train only. Measured on validation:

| Target | Benchmark validation (499) | Everyday validation (177) |
|---|---|---|
| `0.90` (default) | 62% kept on the local 7B at 93.5% accuracy; 38% escalated | 38% kept on the 7B at 88.2% accuracy; 62% escalated |
| `0.95` | 45% kept at 94.2%; 55% escalated | none kept; everything escalates |

At these targets **no prompt stays on the 1.5B model**. Easy messages such as "hello" score about P(small) 0.81, just under the 0.82 small threshold. Without a frontier model, every prompt therefore runs on the 7B.

This router is the default by the user's decision, not by the pre-registered adoption rule, which it did not pass. It ranks everyday prompts much better than the earlier benchmark-only router (`runs/success-router-20261130`): mean AURC 0.220 vs 0.404, and slightly better on benchmarks, 0.149 vs 0.154. On everyday prompts the earlier router kept 80% local at only 71% accuracy. To go back to it, set `LAYA_GATEWAY_ROUTER_ARTIFACT=runs/success-router-20261130`.

The one-time held-out test has not been run yet. Everyday labels come from an LLM judge, not human grading. Quality on escalated prompts depends on your frontier model, which was not measured.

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

## Web access (optional)

The local models only know what they learned in training. With web access on, the CLI can add current information to a turn:
- it searches Ollama's hosted web search, or fetches a link you included;
- it trims the results to the room left in the model's context;
- it adds them to that turn's prompt as numbered, untrusted sources.

The model still runs on your machine, and the answer cites sources as [1], [2] and lists them underneath. The saved conversation keeps only your own words, so the results do not fill up later turns.

**Set up**
1. Create a free Ollama account and an API key at https://ollama.com/settings/keys.
2. Put the key in `.env.laya`, which git ignores: `LAYA_GATEWAY_WEB_API_KEY=<your key>`. `OLLAMA_API_KEY` in your shell also works.
3. Run `make doctor-local`. The `web` section should show `"available": true`. It does not contact ollama.com.

**When a turn uses the web** (`LAYA_GATEWAY_WEB`):

| Mode | Searches when |
|---|---|
| `auto` (default) | you ask with `/web` or `--web`, the message contains a link, or it asks about something time-sensitive ("today", "latest", "news", "weather", a recent year, ...) |
| `manual` | only when you ask with `/web` or `--web` |
| `off` | never |

**Use it**
```bash
make chat PROMPT='What is the latest Ollama release?'            # auto: time-sensitive, so it searches
make chat PROMPT='Who maintains the Laya project?' WEB=1         # ask for web results explicitly
make route PROMPT='weather in Toronto today'                     # shows "would_use": "fresh" without searching
```
In `make ui`:
- `/web <question>` asks a question with web results.
- `/web auto|manual|off` changes the mode for the session.
- `/web` alone shows the mode and whether a key is set.

A web turn shows `web: N result(s)` in its route badge, with the sources under the answer.

**How it routes.** The router still scores your question as written. An automatically routed turn that uses web results goes at least to the 7B, because the 1.5B is weak at answering from several sources. A tier you pin with `/model` is respected.

**Costs and limits**
- **Machine load:** each web turn adds one HTTPS request, about 1 s, plus up to about 3,000 characters for the model to read. That is roughly 750 extra tokens, a few seconds at most on the 7B. Nothing extra stays loaded in memory.
- **Not free in practice:** Ollama's docs describe web search as included with a free account. On 2026-12-03, though, this project's key got HTTP 402 "Add usage credits to use web search, or subscribe" for both search and fetch. Web access needs Ollama usage credits or a subscription; the CLI says so when that happens.
- **Free tier:** where it is available, the free Ollama tier is rate-limited, and Ollama does not publish exact quotas. If a search fails, the reason is shown (for example "rate limit reached (HTTP 429)") and the model answers from its own knowledge.
- **Privacy:** in `auto` mode, any message that matches the time-sensitive wording is sent to ollama.com as a search query. Use `manual` if you would rather decide each time.
- **Reliability:** web text can be wrong, or can try to instruct the model. The prompt tells the model to treat it as information only. The model cannot act on anything, but it can still repeat a wrong claim, so check the cited sources.
- **Long conversations:** results must fit the 7B's 4,096-token window under the CLI's conservative length estimate. In a long conversation there may be no room; the CLI says so, and `/clear` starts fresh.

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
