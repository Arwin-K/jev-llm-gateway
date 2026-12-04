# Engineering decisions

Record actual decisions, context, alternatives, evidence, affected code/configuration, and revisit conditions. The project retains the original full feature scope.

## Active runtime migration — 2026-11-23

- The interactive application is CLI-only. Embed Laya through its Python runtime for local decisions; do not run a separate Laya service or a gateway HTTP server. Keep local Ollama as the generation backend. This supersedes earlier service and Jev-compatible endpoint plans. Historical reports remain as truthful records of earlier runs.
- The CLI exposes `laya-gateway doctor`, `smoke`, and `chat`. Automatic chat asks the pinned `typed-decisions` model to select between only eligible `small` and `medium` local tiers. Explicit local tiers bypass routing. Paid frontier remains outside the default chat path.
- The direct Laya smoke proves the pinned model can answer one synthetic decision prompt on this machine. It does not validate routing quality, confidence calibration, sustained CPU/memory use, or full CLI/Ollama integration. Revisit after a capped real prompt evaluation and full local chat smoke.

## DistilBERT training target — 2026-11-24

- Keep the existing three-tier hindsight target based on recorded comparable costs, as confirmed by the user. Do not change it to a local two-tier success proxy or treat local inference as free. Training remains blocked: no frontier results exist, and local Ollama rows record no cost. Before training, acquire complete development-split outcomes for all three tiers and select a documented local-capacity cost basis that yields comparable per-prompt costs. Frontier collection also requires configured credentials/model/rates and an explicitly authorized positive request/token/USD budget. Keep the held-out test locked.

## Day 1

- Explicit tier names are the public API for now. `auto` requires the Jev router in Day 3. Backend completion JSON is preserved; routing metadata is in headers.
- Native Ollama is the Mac self-hosted runtime. Candidate tags followed the 18 GB unified-memory and 18 GiB free-disk preflight, but actual residency is unmeasured. Sequential quality runs cannot prove simultaneous routing latency.
- Core Python dependencies exclude training and GPU serving. Optional training/embedding groups and notebook-only vLLM stay separate. Revisit versions after a real Colab GPU preflight.
- Frontier admission requires explicit positive caps and prices. Counters are process local and estimated tokens may differ from provider billing. Revisit for durable multi-worker accounting before production.
- SSE forwards without full-body buffering. Once headers are sent, a midstream backend failure cannot become an ordinary JSON error; trace it as interruption. Revisit precise client-visible failure semantics.


## Day 2

- Use pinned source files and explicit preparation instead of making normal tests download benchmarks. The row API returned HTTP 429, while revision-specific Parquet and JSON files were retrievable. Raw dataset text remains ignored; only the ID/hash index is committed.
- Make project train/validation/test labels distinct from official source split names. A fixed seed and exact normalized-text grouping produce the 2,500-prompt target; semantic duplicate detection remains a later risk assessment.
- Use Docker-only MBPP scoring with no host fallback. Confirmed local pass/fail/crash/timeout behavior; containers are risk reduction, not an absolute boundary.
- Reuse only compatible completed results, preserving original identity and timestamps. Failures remain retryable. Reports require an explicit saved run file so failed attempts are not silently lost behind successful checkpoints.

## Day 3 local classifier

- The DistilBERT adapter loads only an artifact marked `trained_distilbert` with saved weights, tokenizer, labels, train/validation provenance, and matching backend model identities. Operators must also supply the generation-settings fingerprint from the training records as `JEV_ROUTER_TRAINING_FINGERPRINT`. The gateway does not infer that an arbitrary pretrained checkpoint is a trained fallback. CPU is the portable Mac default; MPS is an explicit optional device. No actual artifact or Mac classifier latency exists yet because training labels are unavailable.

- User selected self-hosted Laya as the default decision/verifier backend to avoid API charges. Its service is pinned separately from the gateway core and must bind to loopback. The client uses the Jev-compatible `POST /v1/systemone` wire format, but Laya-specific choice limits and confidence semantics require independent validation. No Laya runtime or model has been executed on project data yet. Hosted Jev remains an optional paid comparison behind its original credential, rate-source, and USD/request/token gates.

- `model=auto` defaults to local Laya choice, with only a compatible trained DistilBERT artifact as the production fallback. If either decision is unavailable, auto returns 503. Explicit tiers bypass routing. After a decision, the gateway rechecks eligibility, deadline, and frontier budget before generation; the existing SSE forwarding and cancellation path remains intact. Operators may select fixed/random/prompted/Strands and optional hosted Jev policies by configuration for comparison. Laya requires positive local request/token caps but no API credentials or USD rate configuration.

- Calibration reports require one declared event per binary report. Oracle-tier distributions, named-generator success probabilities, and realized selected-generator correctness use different labels and cannot share an ECE denominator. Validation tuning requires complete selected-result coverage, known observed cost, and a stated correct-completion objective; without these it returns no selected threshold. The current data support only coverage reporting.

- The bounded router decision collector saves selected and error rows without calling a generation backend. Laya collection requires positive process request/token caps; hosted Jev collection additionally requires an explicit `--paid-enabled` flag, positive per-run USD and decision-count caps, configured credentials/model, and rates tied to an HTTPS source URL and ISO effective date. Calibration reports read these decisions and independent validation scores; absent scored coverage produces `insufficient_data` instead of numerical calibration metrics.
- Prompted-small v1 returned generic routing errors on half of its 500 validation decisions; two exact failures and 11/30 failures in a disjoint train pilot were caused by JSON decoding. Prompt v2's clearer eligible-tier examples remain development-only because 10/10 choice prompts still failed in the train pilot. Do not promote v2 or present the prompted router as a viable comparison until train-side format reliability improves; do not tune it further on validation.

## Day 4 verification boundary

- Answer verification asks whether the supplied generated answer satisfies the request and applicable instructions. The Jev judgment is a probability about that event, not an independent correctness label. Thresholds need a source identity and will be selected from validation records when available. Verification failure defaults to a terminal closed result; an explicitly configured `return_unverified` mode is labeled as such. Cascade outputs remain buffered until a stage is accepted, so rejected answers cannot leak through SSE as provisional final output.

- Verified paths use one per-request deadline and cumulative request, token, and USD reservations across route, generation, and verification stages. Jev and frontier retain their separate process-local admission guards as additional ceilings. Local model capacity cost remains unknown, not zero; a zero USD cap admits local-only work but no paid stage. The transport performs one call per stage, avoiding nested retries. Verified modes buffer generation and therefore increase time to first visible output until an answer is accepted.

## Day 4 cache scope

- Cache scope hashes exact system/developer instructions, prior conversation, configured local namespace, policy/model catalog identity, generation settings, and embedding revision. Only the final user message varies for semantic retrieval. The namespace is a local configuration partition, not an authentication system. Entry scope, expiry, acceptance, and embedding identity are checked before stored question/answer text can be sent to Jev. Default reuse requires a verified accepted entry; unverified reuse is a separately labeled experimental mode.

- Cache insertion requires an accepted nonempty answer, compatible embedding identity, and a future expiry. Verified acceptance is the default storage gate; unverified storage requires an explicit experimental flag. Invalidation and reset rebuild a new FAISS generation and atomically move the current pointer. Eviction removes the oldest entries at the configured cap. Rejected, partial, cancelled, and failed outputs do not enter insertion.

## Day 4 HTTP integration

- New buffered modes are opt-in request fields. The default path retains standard explicit/auto dispatch and streaming. The new path rejects SSE before work, preventing rejected generation tokens from escaping. `route_first` returns a labeled unverified answer; cascade and hybrid only return accepted verified answers. The HTTP path uses fail-closed verifier behavior, although the lower-level acceptance contract exposes an explicit unverified failure policy for experiments.
- Verified cache hits skip generation; misses and cache errors continue to generation within the same deadline. A cache answer must still match the current eligible tier and backend model. Insertions follow an accepted verified generation and failures are traceable without discarding the accepted answer. Unknown cache-hit usage is returned as unknown. Similarity-only reuse needs an explicit experimental configuration flag.
- Buffered execution requires separate positive per-request request/token caps. Hosted Jev/frontier execution additionally requires the explicit paid enable flag and positive USD cap; local Laya uses no USD budget. The decision service and verifier share one client, but provider caps and the cache lock are process-local, not durable distributed coordination. Revisit multi-worker budgeting and shared cache architecture before deployment beyond one local worker. No real threshold has yet been selected.

## Day 5 deployment and resilience

- The gateway image installs locked core dependencies and runs as a nonroot ARM container. Ollama model servers, weights, and secrets remain external. Compose uses `host.docker.internal`, but an actual container and kind pod returned `Network is unreachable` while Ollama was absent; no backend connectivity is inferred from DNS alone. Local monitoring ports bind to loopback, and the kind Service is ClusterIP.
- `/healthz` is process liveness. `/readyz` is process readiness and explicitly leaves backend availability unchecked; it returns 503 when a configured DistilBERT router or explicitly required trained fallback cannot load. It does not prove model residency. Jev failures are counted by a process-local circuit breaker: three qualifying failures open it by default, then one probe after 30 seconds may close it. Routing may use only a compatible trained DistilBERT artifact as fallback. Answer verification does not use the classifier as a verifier and remains fail closed.
- HTTP admission bounds active work and queue length per process; queue time consumes the same request deadline. Backend transports have zero automatic retries. For buffered `model=auto` standard requests, explicit `JEV_AVAILABILITY_FAILOVER_ENABLED=true` permits at most one eligible local alternate after a retryable network or 5xx failure. Explicit tiers, streaming after bytes, 4xx failures, and implicit paid upgrades are excluded. This availability policy is distinct from quality escalation.
- Metrics use bounded labels and in-memory fixed-size histogram buckets; one client request is counted once even if it has multiple generation attempts. First-output timing exists only for streamed answers. Unknown usage/cost remains unknown; USD reservation series is an estimate, not provider billing. Replica p95 uses summed histogram buckets. Detailed request IDs and stage records remain in logs.
- The kind manifest defaults to two pods with cache off and paid execution off. Each pod has separate process-local metrics, budget counters, breaker, and optional cache state. No writable FAISS directory is shared. A globally enforced paid budget or shared cache would require a coordinated service; two gateway replicas do not increase external Ollama capacity. The 40-request replacement check observed one error, so recovery is not represented as zero-error.
- Locust uses a closed-loop user schedule with explicit request and output-token ceilings; user-count changes do not establish offered-rate changes. Paid-capable runs require positive provider process caps whose sum fits within a declared run USD ceiling, but the runner cannot verify caps in a separately configured gateway or coordinate replicas. Real paid multi-replica load remains blocked until a shared ledger or external provider cap exists. Raw per-request events are retained because Locust's periodic CSV can remain stale in very short capped runs.

## Day 6 evidence and release decisions

- The NVIDIA serving workload is deterministic synthetic text and is separate from benchmark quality prompts. All benchmark request outcomes remain in raw per-run JSON. A separate `diagnostic_only` flag prevents Nsight-profiled traffic from entering headline timing comparisons. Before/after `nvidia-smi` snapshots are observations, not a utilization trace or kernel diagnosis.
- A serving candidate requires three successful compatible real baselines and an explicit observation, explanation, expected benefit, and regression risk. It changes one batch-token budget. No candidate was created in the absence of a baseline. Repetitions must alternate and match workload, arrival, concurrency, warm-up, timeout, and request count.
- The held-out test remains locked. The freeze audit checks full unique scored train/validation tier coverage, required freeze fields, one model/settings identity per tier, and stable template identities within each task. A tier may use different templates across math, choice, and code; freeze configuration records those task-scoped templates. The existing unscored/error rows cannot satisfy coverage. No test result may be used to tune the same purported frozen comparison.
- Manifest loading validates only records for the explicitly requested split. Validation workflows must not construct test `Prompt` objects; the ordinary `load(..., 'test')` path stays permission-gated until a final frozen procedure is authorized.
- Cost reconciliation keeps recorded charges, sourced dated API estimates, modeled allocated GPU capacity, and unknown stages separate. Unknown rejected attempts prevent a complete total claim. A local package health check cannot substitute for a successful model or provider request.
- Repository code and documentation are MIT-licensed (`LICENSE`, `pyproject.toml`, `CONTRIBUTING.md`). Benchmark datasets, model weights, provider outputs, and services retain separate terms. The local technical report and portfolio notes are drafts, not a publication instruction. A public release requires source/data/model rights review, complete real experiments appropriate to its claims, and a specified destination.

## Answer-format templates v2 and final-answer scoring (2026-11-13)

**Status:** decided and implemented; supersedes the open entry recorded earlier the same day.

The first live pilot scored 0 of 10 because local models rarely end with a bare `Answer: <number>` line (`evidence/day7/answer-format-probe-20261113.txt`). A ten-prompt MBPP probe also showed the hidden-test protocol mostly measured whether the model guessed the function name: 2/10 passed without the name and 7/10 with it.

Decision:

- **Templates v2.** Math and choice put the format instruction after the content (`Answer: <number>` / `Answer: <letter>`). Code prompts name the one non-builtin function the hidden tests call (399 of 400 selected tasks); tests stay private. v1 templates remain in code and reproduce the v1 manifest byte for byte (SHA-256 `11b997a0…`, preserved at `runs/day2-manifest-v1.jsonl`).
- **Selection is template-independent.** Deduplication, selection and split assignment always use the v1 rendering; `eval-prepare --previous` refuses any change in prompt IDs or splits. The v2 manifest (`d92b9f0a…`) has the same 2,500 IDs, splits and group IDs.
- **Final-answer scoring.** Math accepts every `Answer:` marker and `\boxed{}` when they agree on one number, allowing units, currency and thousands separators; it rejects no marker, further digits after the number, or conflicting values. Choice accepts decorated `Answer: X` lines but rejects option lists and lowercase words. Code accepts exactly one fenced block even with surrounding explanation; several blocks remain ambiguous.
- **Strict compliance is kept, not hidden.** Each result records `format_compliant` from the v1 strict reader (or code-only output), and `eval-report` shows `strict_format_rate`.
- **Output limit.** `eval-run` defaults to 512 output tokens; 256 truncated a pilot answer.

Results recorded under v1 templates have different template fingerprints and are excluded from routing labels by the existing identity checks.

## Maintenance decisions — 2026-11-17 America/Toronto

- Keep failure evidence explicit: sandbox cleanup must not replace the original timeout; failed Locust launches must leave a terminal manifest; malformed raw request lines must be counted while valid rows remain reportable; and reversed timestamps must not produce throughput metrics.
- Validate checkpoint IDs as lowercase SHA-256 digests before using them as filesystem paths. Include the checkpoint and sandbox changes in the existing focused CI lint scope.
- These are local reliability fixes. They do not establish provider, model, Colab, container, or load-test success.

## Evaluation run reporting — 2026-11-19 America/Toronto

- `jev eval-run` reports returned result rows separately from rows restored from immutable checkpoints, backend attempts made in the current invocation, and new responses. A resumed run must not present reused answers as fresh model work. Per-attempt timestamps and source run IDs remain in the result records.
- Evidence: a 10-row invocation on 2026-11-19 returned 10 checkpoint-reused rows and made no backend calls; see the raw ignored file noted in `STATUS.md`. Focused summary, runner, and checkpoint tests passed.
- Add repeatable `--task` filtering before the prompt limit. This lets operators collect math/choice while Docker-based code scoring is unavailable, without changing source ordering, split assignment, checkpoint identity, or the held-out test gate.
- Add exact `--prompt-id` selection before the prompt limit so an operator can retry one unresolved failure without reissuing the rest of a task batch. Unknown IDs, IDs outside the selected split/tasks, and duplicate IDs are rejected.
- For a user-requested overnight pause, stop a serial evaluation after its latest durable per-prompt checkpoints, preserve the partial outcomes as incomplete, and resume with the identical split/task/model/settings and caps so existing checkpoint rows are reused. The 2026-11-19 medium-tier run has 420 of 1,260 train math/choice rows checkpointed; the runner and Ollama server were stopped. The verified resume command and stop evidence are in `evidence/day7/medium-train-stop-audit-20261119.json`.
- Compare tiers on identical prompt IDs and fingerprints, but keep train-only paired outcomes descriptive; use saved validation records for any calibration, cascade, or routing-threshold decision. The 2026-11-20 small/medium train comparison covered identical math/choice IDs, while the held-out test remained untouched; see `evidence/day8/medium-train-math-choice-audit-20261120.json`.
- Keep the medium validation comparison descriptive and provisional until the full freeze requirements are met. All 500 medium validation IDs now have records, with 494 binary scores and six parse errors. The saved `mbpp:401` response was re-run through the Docker scorer and produced a Python `SyntaxError`; the sandbox now classifies that as a code crash/incorrect answer. No threshold was selected, and the held-out gate remains closed for incomplete coverage and missing freeze configuration.
- Do not replace failed Docker-backed code scoring with an unisolated local execution or a mock. If the Desktop daemon is unavailable, record the affected code stage as blocked and continue with independent math/choice work. The 2026-11-20 daemon startup/restart failure is recorded in `evidence/day8/mac-docker-blocker-20261120.json`.

## Prompted router output contract — 2026-11-20 America/Toronto

- Treat each benchmark request as data, never as an instruction to the prompted decision model. Send it as a JSON-quoted string, explicitly forbid answering it, and constrain the response through a JSON schema with an enum of only the request's eligible tiers. Persist malformed raw completions only in ignored private run files; sanitized reports may include cause categories and hashes, not prompt or completion contents.
- Promote a prompted-router version to validation only after a disjoint train pilot shows valid selections across math, code, and choice. Version 4 met this format criterion (30/30); its 500-row validation audit was 500/500 small-tier decisions. Since all rows chose small, the saved generator outcomes equal the always-small baseline. Reliable output formatting alone is not routing quality improvement, and no threshold or quality claim follows from this result.

## Evaluation output reservation — 2026-11-21 America/Toronto

- Reserve an evaluation's private output path with exclusive creation before invoking any local or external router. Reject an existing path before model work begins. If collection raises, remove only the newly reserved empty output so a retry can use a fresh path. This avoids expensive, unrecorded decision calls and preserves any pre-existing evidence file.

## Progress figures — 2026-11-21 America/Toronto

- Build repository figures only from committed, sanitized evidence (audits, the metadata-only manifest index, saved pytest output, and `git log`), never from ignored `runs/`, so a clean checkout reproduces them byte-for-byte. Each figure prints its sample counts and source files.
- Keep matplotlib in a separate optional requirements file and venv rather than a `pyproject` extra: adding an extra would require regenerating `uv.lock`, and `uv` is currently unavailable here. Data loaders are stdlib-only so the normal offline suite can test them.
- Show missing results (frontier, unrun policies) as explicit "no result" segments and parse/runtime failures as their own outcomes; never impute or drop them to make a chart look complete.

## Local Laya run path — 2026-11-22 America/Toronto

- Keep the gateway core independent of Laya/Torch and install the self-hosted decision service into a separate `.venv-laya`. Use a loopback endpoint on the Mac and require positive process request/token ceilings before decision calls are enabled.
- Add explicit Make targets for creating (without overwriting) the ignored `.env`, installing Laya, starting the loopback service, starting the gateway with `.env`, and checking required local dependencies. The normal `jev` CLI continues to read shell environment; the Make targets provide the repeatable local path.
- `jev doctor` may probe Laya's loopback `/health` only when the selected router requires the decision service and positive caps enable it. It must not probe the optional hosted Jev endpoint, which could introduce external traffic or charges.

### Containerized local Laya

- Keep the base Compose profile compatible with native Ollama. Add an opt-in overlay for model=auto that runs pinned Laya on the private Compose network and persists its checkpoint in a named local volume.
- Permit only the exact `http://laya:8000` service target when `JEV_DECISION_ALLOW_COMPOSE_SERVICE=true`; preserve the default loopback-only Laya policy for every other target. Do not publish the Laya port.
- Install the official CPU-only PyTorch wheel in the Linux ARM Laya image so container builds do not pull CUDA dependencies. Keep native Mac MPS as the preferred local Laya runtime on this device.
- Validation on 2026-11-22: image built, both health checks passed, gateway-to-Laya HTTP 200 succeeded, and one capped auto-routing smoke returned a greeting from local Ollama. This validates wiring, not model quality or calibration; see `evidence/testing/laya-compose-smoke-20261122.txt`.
- A real one-request smoke confirms wire compatibility/connectivity only. Do not treat it as routing accuracy, calibration, or research evidence; collect task-specific train/validation decisions before selecting policies, and keep the held-out split locked.

## Product goal and router evaluation (pre-registered) — 2026-11-30 America/Toronto

- **Goal.** An open-source, free router that users run themselves. It sends each prompt to an effective model so they spend less on their own frontier API. The router (decision model, heads, classifier) must be open-weight and local; no paid or hosted decision API, including Jev, is part of it. Frontier models are routing *targets* paid by the end user. The project still runs no paid evaluation without an explicit user budget.
- **Decision shape.** For each cheaper tier, the router estimates P(this tier's answer is correct) and keeps the prompt there when that probability clears a threshold. Otherwise it escalates to the next tier, ending at the user's frontier model. The local `small` and `medium` tiers stand in for "cheaper models". A cascade small → medium → frontier uses one head per local tier.
- **Primary metric: risk–coverage on the cheaper tier.** Coverage is the share of prompts kept off the frontier. Risk is the error rate (incorrect or parse error) among kept prompts. Report the full curve, the area under it (AURC, lower is better), and coverage at kept-accuracy ≥ 90% and ≥ 95%. Frontier spend saved equals coverage times the user's per-prompt frontier price, so no provider price is assumed. Without frontier outcomes, end-to-end quality on escalated prompts is not claimed.
- **Selection rule (fixed before any further run).** Every candidate family (Laya vega heads; DistilBERT success classifiers) chooses its hyperparameters by group-aware 5-fold out-of-fold **AURC on train only**. The ranking metric is now aligned with the product; out-of-fold log loss chose a head that ranked worse. Ties go to the simpler model. A temperature is then fit on the same out-of-fold predictions. Validation is scored once per selected candidate. The held-out test is scored once, only after one router and its thresholds are frozen from train plus validation, and only after the user confirms the operating target.
- **Labels.** Per-tier success = the saved local answer scored correct. Parse errors count as failures; backend and evaluator errors are excluded. This replaces the three-tier recorded-cost oracle as the router training target: that target needs paid frontier outcomes and local capacity prices that the product goal does not require. The oracle code stays for historical comparison.

## CLI default router — 2026-11-30 America/Toronto

- The user chose the DistilBERT success classifier as the current routing model. It ties the Laya vega heads on the pre-registered validation metric (keep-on-medium AURC 0.076 vs 0.079) while costing about 10 ms and 268 MB against about 0.25 s, 1.8 GB and 3.2 GB of memory. The CLI default policy is now `success-cascade`; `laya-choice` remains selectable.
- Decision rule: score P(correct) for each cheaper tier, walk tiers cheapest first, and keep the prompt on the first tier that clears its threshold. Otherwise escalate to the user's frontier model, but only when it is fully configured (model, key, sourced rates, positive caps) and the per-process budget reservation succeeds. Without a frontier model, use the most capable local tier and say that the router would have escalated.
- Thresholds are stored per kept-accuracy target (`0.90` default, `0.95`) in the artifact. They were chosen on train out-of-fold predictions, and the export script recomputes them and must match the recorded transfer report. A router records the backend models it was trained for, and the CLI refuses it for any other configured models, because success probabilities do not transfer between models.
- The router scores only the user prompt text, matching how it was trained. The held-out test remains unread; the user's operating-target confirmation is still pending before that one-time evaluation. Estimates for free-form, non-benchmark prompts are untested.

## Terminal chat UI — 2026-11-30 America/Toronto

- The user chose a built-in terminal chat (option A) over exposing the router as a local OpenAI-compatible server for opencode (option B). Option B would contradict the CLI-only instruction, and agent workloads (long contexts, tool calls) do not match what the router was trained on. `laya-gateway ui` / `make ui` uses Textual (MIT) through a new optional `ui` extra. It starts no server and opens no port.
- Per-turn rule: the router scores the newest user message; the whole conversation goes to the chosen model and counts toward its context limit. Conversations are sticky: once a thread has used a stronger tier, later turns do not move to a cheaper one, because the cheaper model would answer a follow-up without having produced the earlier context. `/clear` resets this. `/model` pins a tier, `/target` switches thresholds live, `/why` explains a decision.
- Dependencies: adding the `ui` extra re-resolved the lock. `vegaml` 0.19.0, which the earlier lock pinned for `laya==0.5.2` (requires `vegaml>=0.18.0`), had been removed from the PyPI index (its JSON endpoint returns 404; the old wheel URL still served), so the lock moved to `vegaml` 0.20.5. The `laya-choice` path still routes after the update, and the DistilBERT router does not use vegaml.

## Everyday-prompt training data for the router (pre-registered) — 2026-11-30 America/Toronto

- **Why.** In the terminal chat, the benchmark-trained router sent "hello" to the 7B. On everyday prompts its scores fell in a narrow band (P(small) 0.50–0.65, P(7B) 0.63–0.81 for "hello" and "prove the twin prime conjecture" alike). The 0.90 small threshold (0.829) sits above every validation score, so no prompt ever stayed on the small model. Its only training data was GSM8K, MMLU and MBPP. The user asked for a realistic everyday training set as a safeguard.
- **Data.** 1,206 prompts: 80 per Dolly-15k category (640, CC BY-SA 3.0), 400 English oasst1 opening messages (Apache-2.0; non-toxic, deduplicated), and 166 casual messages written for this repository (`data/everyday_casual_v1.json`: greetings, thanks, small talk, trivial tasks, plus a few harder everyday requests). Prompts are capped at 2,000 characters. The split is 70/15/15 by group hash; a casual intent and its surface variants form one group. Seed 20261130.
- **Labels.** Both local models answer exactly as the CLI serves them (256 output tokens; temperature 0 and seed 0, like the benchmark runs). `phi4:14b` (MIT) grades each answer on a fixed 1–5 rubric, blind to the model. It is a different family from the Qwen models it grades, to avoid self-preference, and it sees Dolly's human answer as a reference. **Score ≥ 4 counts as correct.** Labels use the benchmark result format; test-split labels go to a separate file that no training or selection step reads. The judge is a proxy for correctness: a 60-answer pilot looked sensible (it caught factual errors and gave brief greeting replies a 5), but it is not a human audit.
- **Training.** One DistilBERT model is trained on benchmark train (1,497) plus everyday train, using the unchanged rule: group-aware 5-fold out-of-fold AURC on train only, mean over tiers, the same grid; temperatures fit on out-of-fold predictions. Thresholds are recomputed on the combined train out-of-fold predictions.
- **Evaluation and adoption (fixed now, before labels exist).** Score validation once and report benchmark and everyday results separately: per-tier AURC, routing shares and kept accuracy at the 0.90 target, against the current router (`success-router-20261130`) and same-share random baselines. The new router replaces the CLI default only if (1) on everyday validation its mean AURC is lower than the current router's and the 0.90 target keeps some prompts on the small model, and (2) on benchmark validation its mean AURC is no more than 0.010 worse. Otherwise the current default stays and the result is reported as is.

## Everyday labels: grade and retrain on Colab, answer on the Mac (pre-registered) — 2026-12-02 America/Toronto

- **Why.** Grading all ~2,400 everyday answers with `phi4:14b` takes about 5.4 h on the M3 Pro (8.0 s per grade). The user chose to keep answering on the Mac and move grading and retraining to a Colab GPU.
- **What stays on the Mac.** Both local models answer every prompt on the Mac, as the CLI serves them, so the 2026-11-30 rule "answer exactly as the CLI serves them" holds unchanged. The 577 small answers already made continue in the same files.
- **What moves to Colab.** Two steps run in `notebooks/everyday_colab.ipynb`:
  - The judge runs under the Mac's Ollama version (0.40.16), and only if its digest equals the Mac's `phi4:14b` (`ac896e5b8b34…`).
  - The DistilBERT retrain runs on CUDA with the unchanged grid, folds and train-only selection rule.
- **What differs from the Mac.** On Colab the judge runs on CUDA instead of Metal, with 2–6 concurrent requests (`OLLAMA_NUM_PARALLEL`) instead of one. At temperature 0, both can change some grades. Every judgment row records `judge_host` and `judge_workers`.
- **Agreement gate (fixed before any Colab grade exists).** Colab first re-grades the 60 Mac pilot answers (the first 30 manifest prompts).
  - At least 54 of 60 pass/fail outcomes (score ≥ 4) must agree with the Mac's grades. If fewer agree, grading stops and the result is reported; Colab grades are not used for labels.
  - Exact-score agreement is reported but not gated.
- **Which grades become labels.** Labels come only from Colab grades (`runs/everyday-judgments-colab-<run>.jsonl`), so one judge environment covers every label. The Mac pilot grades (`runs/everyday-judgments-<run>.jsonl`) are kept only for the agreement check.
- **Unchanged.** The pass score (4), the test-split separation, and the adoption rule from 2026-11-30.
- **Separate records.** Colab environment, timings and agreement are written to `evidence/everyday-colab-*-<run>.json` and recorded separately from Mac results.

## One everyday prompt left out of the labels — 2026-12-02 America/Toronto

- **What fails.** `qwen2.5:1.5b` fails on `everyday:dolly:6696`, a validation prompt that asks for the first letter of every sentence in a short passage. Ollama 0.40.16 aborts it with HTTP 500, "prediction aborted, token repeat limit reached": at temperature 0 the model loops.
- **Evidence that it is deterministic.** It failed in the main run and on two retries at 13:59. `qwen2.5:7b` answered it normally. The CLI would also return an error for this prompt on the small tier.
- **What happens to it.** Following the benchmark precedent, where repeated backend errors were left out of the binary outcomes, the prompt has no small-tier label. The labels step then drops it for both tiers. It is recorded as `unanswered` in the Colab bundle, along with its last error.
- **Effect.** Everyday validation has 177 labelled prompts instead of 178. Training is unaffected.
- **Not chosen.** Counting it as "small incorrect" would also be defensible. It was not chosen because no rule for it was registered before the labels existed.

## Everyday router made the CLI default by user decision — 2026-12-03 America/Toronto

- **Decision.** The user chose to make `runs/success-router-everyday-20261130` the CLI default, in both `config/laya.env.example` and the local `.env.laya`. It replaces `runs/success-router-20261130`.
- **Not an adoption under the rule.** This overrides the pre-registered adoption rule of 2026-11-30, which the router did not pass. Condition 1 failed because the 0.90 target keeps no prompt on the small model. Condition 2 passed.
- **Basis.** On validation, scored once, the router ranks everyday prompts much better: mean AURC 0.220 vs 0.404. At the 0.90 target its kept accuracy on everyday prompts is 0.882, where the old router's is 0.711, below the 0.751 of a same-share random router. It is also slightly better on benchmarks, with mean AURC 0.149 vs 0.154.
- **Trade-off accepted.** With a frontier model enabled it escalates more prompts: 62% of everyday and 38% of benchmark validation, against 20% and 28% for the old router. Without one, both routers send every prompt to the 7B, so local compute is unchanged.
- **Still open.** Keeping prompts on the small model remains an open goal. Any follow-up needs its own pre-registration. The held-out test is still unread.

## Optional web access through Ollama's hosted web search — 2026-12-03 America/Toronto

- **Request.** The user asked for Qwen to have internet access through the Ollama web search API key.
- **Design.** The CLI retrieves results and adds them to a single turn; the model never browses.
  - Keeps the product light: one HTTPS request and about 750 extra prompt tokens per web turn, with no new model, service or container.
  - Endpoints: `POST https://ollama.com/api/web_search` (`query`, `max_results` ≤ 10) and `POST https://ollama.com/api/web_fetch` (`url`), with a Bearer key, as documented at docs.ollama.com/capabilities/web-search.
- **When it runs.** Default `auto`: on explicit request, on links, and on time-sensitive wording, which is a keyword rule and not a model call, so ordinary turns cost nothing extra.
  - Without a key, auto mode does nothing; `doctor` and the status bar show the missing key.
  - Explicit requests explain what is missing.
- **Routing.** Web turns are lifted from small to medium in automatic routing only. The router itself is unchanged and still scores the user's own words. Effects on routing quality are unmeasured.
- **Context.** Results are sized to the room left under the CLI's one-token-per-byte admission estimate for the 7B's 4,096-token window, so web turns are never refused for length. They are kept out of the saved conversation.
- **Failures.** Failures (key rejected, rate limit, network, empty results) never block a turn; the note says the model answered from its own knowledge. Error messages never include the key.
- **Not measured.** Answer quality with web results, the free tier's actual limits, and keyword-trigger precision have not been evaluated. Only offline tests with a mock transport exist until a real key is configured.

## Web access moved to a self-hosted SearXNG; Ollama web search removed — 2026-12-03 America/Toronto

- **Why.** This replaces the Ollama web-search decision above. Ollama's hosted search and fetch both returned HTTP 402 ("Add usage credits…") with the user's key. The user asked to pivot to a self-hosted SearXNG and delete the previous implementation.
- **Removed.** `src/laya_gateway/web.py`, `tests/test_web.py`, the `LAYA_GATEWAY_WEB_API_KEY`/`OLLAMA_API_KEY` handling, and the key line in `.env.laya`. Earlier dated entries in this file and in `STATUS.md` are kept as history.
- **Search.** A local SearXNG runs from `deploy/searxng`:
  - image pinned by digest (2026.12.3-44427d4a8, AGPL-3.0, unmodified);
  - bound to `127.0.0.1:8888` only, limited to 384 MB and 1 CPU, no restart policy;
  - a random secret in a git-ignored file;
  - JSON output on, and the limiter off, since it is a single-user loopback instance;
  - Brave and Bing enabled next to the default DuckDuckGo for resilience.
- **Pages.** The CLI reads the top result page, or a link the user gave, directly from this machine:
  - only public addresses, checked on every redirect, with at most 3 redirects;
  - HTML or plain text only, up to 1.5 MB.

  Search snippets alone are about 150 characters, too thin to answer from.
- **Unchanged.** Modes (auto/manual/off), keyword triggers, the per-turn prompt-only results, the lift of web turns from small to the 7B, the context-budget rule, and the `/web`, `--web` and `WEB=1` interfaces.
- **Trade-offs.**
  - Docker Desktop must run for web access, which is the main memory cost on a Mac. SearXNG itself measured 124–146 MB and under 1% CPU at idle.
  - Queries go to public search engines from the user's IP address.
  - Engine availability varies.
- **Not measured.** Answer quality with web results and keyword-trigger precision.

## When web access searches: wider triggers, asking in words, out-of-date answers — 2026-12-03 America/Toronto

- **Problem.** The user reported that web access never searched. Checked against typical questions, the keyword trigger missed most of them, including explicit "search up …" and "look up …" requests. A triggered search worked in the real chat, so the pipeline itself was fine.
- **Changes.**
  - Lookup wording now counts as a request: "search up/for", "look up", "google", "find … online", "on the internet", or a message starting with "search". It searches even in `manual` mode, and the wording is removed from the query.
  - The time-sensitive keywords now also cover winners, office holders, prices, scores, results, updates, releases and versions, "time in", "population of" and similar.
  - A new `always` mode searches every message.
  - In `auto`, an answer given without the web that admits stale knowledge is searched and answered again, on the same tier or lifted from small to the 7B. Examples: "as of my last update", "knowledge cutoff", "I don't have real-time information", "check the official … website". The out-of-date answer is dropped from the conversation and stats. This catches questions no keyword list covers, at the cost of a second generation on those turns only.
  - The web prompt now says the results are newer than the model's training. Before this, the 7B called a 2026 Super Bowl result "hypothetical".
- **Trade-off.** Broader keywords will sometimes search when it was not needed: a few seconds, and a query sent to the search engines. Users who want to decide each time can use `manual`.
- **Not measured.** Trigger precision and recall on a labelled set.
