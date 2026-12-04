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

The local models only know what they learned in training. With web access on, the CLI adds current information to a turn:
- it searches a **self-hosted SearXNG** running on your machine, or takes a link you included;
- it reads the top result page, or your link, directly from your machine;
- it trims everything to the room left in the model's context, and adds it to that turn's prompt as numbered, untrusted sources.

The model still runs locally. The answer cites sources as [1], [2] and lists them underneath. The saved conversation keeps only your own words, so results do not fill up later turns. There is no account or API key, and no per-search cost.

**Set up:** start Docker Desktop. `make ui` does the rest:
- It starts SearXNG before the chat opens. The first run also creates a private secret and pulls the pinned image, about 100 MB.
- It removes the container when the chat ends: `/quit`, Ctrl+C, an error, or closing the terminal.
- If Docker is not running, the chat opens anyway, without web access, and says so. Docker Desktop is not started for you.
- If SearXNG was already running (from `make web-up` or another open chat), it is left running when this chat ends.
- With `LAYA_GATEWAY_WEB=off`, SearXNG is not started at all.
- A force-killed chat (`kill -9`) cannot clean up; `make web-down` removes what it left.

For `make chat` or `make route`, start and stop it yourself:
```bash
make web-up        # start SearXNG and wait until it is healthy
make doctor-local  # "web" should show "searxng_running": true and "available": true
make web-down      # stop it
```
SearXNG listens only on `127.0.0.1:8888`, so no other machine can reach it. It does not restart on its own. It uses about 125 MB of memory and under 1% CPU when idle, capped at 384 MB and one CPU. Docker Desktop itself also has to be running, and on a Mac that is the larger cost.

**When a turn uses the web** (`LAYA_GATEWAY_WEB`):

| Mode | Searches when |
|---|---|
| `auto` (default) | you ask: `/web`, `--web`, or wording such as "search up", "look up", "google", "find … online"; the message contains a link; or it asks about something current ("today", "latest", "news", "weather", "who won", "who is the CEO/president of", prices, scores, releases, versions, "time in", ...). If an answer given without the web says its knowledge may be out of date ("as of my last update", "I don't have real-time information"), the question is searched and answered again. |
| `always` | every message; slower, but never misses |
| `manual` | only when you ask (`/web`, `--web`, "search up", "look up", ...) |
| `off` | never |

Ordinary chat, maths, coding and explanation questions do not search in `auto`. When the second try replaces an out-of-date answer, both answers stay on screen with a note between them, but only the searched answer stays in the conversation. In a real run, "what are the specs of the M5 MacBook Pro?" first got an invented answer describing M1 chips; the second try answered from Apple's spec page.

**Use it**
```bash
make chat PROMPT='What is the latest Ollama release?'            # auto: time-sensitive, so it searches
make chat PROMPT='Who maintains the Laya project?' WEB=1         # ask for web results explicitly
make chat PROMPT='Summarize https://example.com/some-article'    # reads that page directly
make route PROMPT='weather in Toronto today'                     # shows "would_use": "fresh" without searching
```
In `make ui`:
- `/web <question>` asks a question with web results.
- `/web auto|always|manual|off` changes the mode for the session.
- `/web` alone shows the mode and the SearXNG address.

A web turn shows `web: N result(s)` in its route badge, with the sources under the answer.

**How it routes.** The router still scores your question as written. An automatically routed turn that uses web results goes at least to the 7B, because the 1.5B is weak at answering from several sources. A tier you pin with `/model` is respected.

**Settings** (`.env.laya`): `LAYA_GATEWAY_WEB_SEARXNG_URL` (default `http://127.0.0.1:8888`), `LAYA_GATEWAY_WEB_MAX_RESULTS` (1–10, default 5), `LAYA_GATEWAY_WEB_READ_PAGES` (0–3 top results read in full, default 1; 0 uses search snippets only), `LAYA_GATEWAY_WEB_MAX_CHARS` (default 3,000).

**Costs and limits**
- **Machine load:** a web turn adds one local search (SearXNG waits up to 3–6 s for the public engines) and one page download. The 7B then reads up to about 3,000 more characters, roughly 750 tokens, which takes a few seconds at most.
- **Privacy:** SearXNG forwards your query to public search engines from your own IP address, without cookies or an account. As configured, those are DuckDuckGo, Brave, Bing and Google's custom search, queried in parallel. On 2026-12-03 Bing returned a connection error and the other three answered. Pages are downloaded directly from your machine. In `auto` mode, any message matching the time-sensitive wording is searched; use `manual` if you would rather decide each time.
- **Page reader safety:** the reader accepts http(s) links only, and refuses links with credentials and any host that resolves to a private, loopback or link-local address, re-checked on redirects. It follows at most three redirects, reads HTML or plain text only, and stops at 1.5 MB.
- **Reliability:** public engines sometimes throttle or fail. SearXNG then returns fewer or no results, and the CLI says it answered without web results. Web text can be wrong or can try to instruct the model. The prompt tells the model to treat it as information only, and the model cannot act on anything, but it can still repeat a wrong claim, so check the cited sources.
- **Long conversations:** results must fit the 7B's 4,096-token window under the CLI's conservative length estimate. In a long conversation there may be no room; the CLI says so, and `/clear` starts fresh.
- **Licence:** SearXNG is AGPL-3.0. It runs here unmodified from its official image and is not redistributed by this project.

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
