# Engineering status — 2026-10-27, America/Toronto

## Maintenance block — 2026-11-17 America/Toronto

Six maintenance fixes were completed as separate local commits: sandbox timeout outcomes are preserved when cleanup fails; checkpoint digest paths are validated; Locust launch failures leave terminal manifests; malformed event lines are counted while valid observations remain reportable; focused CI lint covers the checkpoint and sandbox paths; and reversed Locust intervals are rejected before throughput calculation. Focused offline checks passed for each code change. The final `make verify` run (run ID `maintenance-offline-20261117`) passed compileall and 149 tests, with one existing Starlette deprecation warning; raw output is `evidence/testing/maintenance-offline-20261117.txt`. The CI workflow itself was not run remotely. No model, provider, container, Colab, or load experiment was started.

The Day 1 gateway implements explicit-tier text chat, SSE, tracing, diagnostics, and a Colab serving notebook. `model=auto` and Jev routing are Day 3 work. No model inference, frontier call, Colab GPU run, training, or load test occurred.

| ID | Change | Verification and status |
| --- | --- | --- |
| D1-01 | Scope and runtime profiles | Full scope mapped. |
| D1-02 | Mac and Colab preflight | Sanitized Mac preflight; Colab GPU pending. |
| D1-03 | Package and CLI | Fresh venv install, import, CLI help, uv lock. |
| D1-04 | Backend configuration | Config invalid/disabled cases pass. |
| D1-05 | API contract | API contract tests pass; localhost health later returned HTTP 200. |
| D1-06 | Async HTTP transport | Mock HTTP forwarding passes. |
| D1-07 | Small Ollama adapter | Ollama small adapter offline-tested; real answer pending. |
| D1-08 | Medium Ollama adapter | Medium residency adapter offline-tested; live memory/load pending. |
| D1-09 | Frontier admission guard | Frontier budget admission tested; paid call disabled. |
| D1-10 | Nonstreaming dispatch | Explicit dispatch mock-tested; live backend pending. |
| D1-11 | SSE forwarding | Fragmented SSE and completion tested; live stream pending. |
| D1-12 | Deadlines and errors | Timeout and sanitized error tests pass. |
| D1-13 | Request traces | Secret-free trace structure tested. |
| D1-14 | Diagnostics and smoke | Doctor reports both models unavailable; smoke failure path tested. |
| D1-15 | Colab notebook | Notebook JSON and cell syntax validate; no Colab cells executed. |
| D1-16 | Runtime profiles | Core venv has no torch/CUDA/NVIDIA/vLLM packages. |
| D1-17 | Profile integration tests | Mac and Colab URL profiles pass offline integration; real models pending. |
| D1-18 | Setup and evidence | Quickstart and evidence ledger prepared; clean-reader walkthrough pending. |

Final offline suite after `uv sync --locked`: 15 passed, one third-party Starlette deprecation warning, 0.16 seconds; raw output is in `evidence/day1/mac-offline-20261027-1314.txt`. A brief loopback gateway returned HTTP 200 from `/healthz` under elevated sandbox permission; the default sandbox denied socket binding. `jev doctor` returned `ConnectError` for both Ollama tiers and `frontier.configured=false`; raw report is in `evidence/day1/mac-doctor-20261027-1314.json`.

## Unmet Day 1 gates and handoff

- Install/start native Ollama, check disk, pull the small then medium models, run bounded answers, and record model IDs, load time, `ollama ps`, and memory pressure. Only 18 GiB of disk was free at preflight.
- Supply a Colab GPU runtime and upload a committed source archive to run/export the notebook. GPU allocation, vLLM compatibility, and requests remain unverified.
- Supply frontier key/model/current rates and explicit positive caps before any paid call. Process-local caps do not replace provider account limits.
- Perform a clean-reader install and real-path smoke. Offline mock tests do not prove three-tier live routing.

Next Mac command after installing Ollama: `ollama pull qwen2.5:1.5b`, then `.venv/bin/jev doctor`; start `.venv/bin/jev serve` and run `.venv/bin/jev smoke --tier small`. No project job, training checkpoint, or paid request is running.

## Day 2 — 2026-10-28 America/Toronto

Sixteen substantive local commits cover D2-01 through D2-18, with D2-02–04 combined into one adapter commit to meet the requested 16-commit target. Implementation includes frozen manifest preparation, isolated code scoring, task scorers, bounded evaluation, resumption, audit export, hindsight labels, cost states, quality reports, and separate serving baselines. D2-18's real-measurement checkpoint is partial: source acquisition and sandbox fixtures succeeded, but configured generation tiers were unavailable, so no model answer quality or latency was measured. The test split remains unused. See `DAY2_HANDOFF.md` for counts, commands, and blockers.

## Day 3 — 2026-10-29 America/Toronto, block 1

D3-01 defines a shared decision with explicit probability event and identities. D3-02 adds fixed and request-ID-seeded random policies with eligibility gates. D3-03 prepares training labels only from complete, identity-compatible, real train observations. The existing private Day 2 run contains two validation backend errors and zero train results, so the current labeled training subset is **0 of 1,500**; class balance and trained accuracy cannot yet be measured. Local policy checks are offline fixtures, not backend inference.

## Day 3 block 2

D3-04 adds a repository-source Colab notebook and optional weighted DistilBERT trainer; code and CLI entry points are syntax and offline checked, but training is pending because the 1,500 train prompts have zero complete observed labels. D3-05 validates trained artifact provenance and compares predictions before and after reload in the real training path; no artifact exists to exercise that check. D3-06 adds an artifact-gated CPU/MPS inference adapter with explicit configuration compatibility. No Mac inference latency or memory can be measured without a trained artifact.

## Day 3 block 3

D3-07 adds bounded prompted-small routing with strict JSON parsing; no local Ollama inference was available. D3-08 adds a one-request TypeSafe System One client with explicit paid admission and offline contract fixtures, using the current official endpoint and schema. D3-09 adds typed Jev choice routing with versioned backend descriptions and preserves the choice distribution as a routing-choice probability, not generator-answer correctness. Jev credentials, model, rates, and positive caps are absent, so live Jev calls remain disabled.

## Day 3 block 4

D3-10 asks one typed success question per eligible generator in a single budgeted Jev request; thresholds require an explicit validation selection ID and none exists yet. D3-11 implements the official local Strands typed server path; checkpoint download and real serving remain blocked by unverified disk/memory headroom. D3-12 adds offline failure checks for ineligible selections, context limits, provider disablement, malformed decisions, deadlines, and budget denial. No test used a real decision service or paid backend.

## Day 3 block 5

D3-13 adds defined-event Brier, ECE, reliability bins, and SVG output. D3-14 selects thresholds only from saved validation cases with known costs and explicit quality/coverage objectives; no case set is available for a selection. D3-15 adds fixed/random/oracle/router validation replay and a cost-quality SVG. The real stored run produced ten policy coverage rows and **zero plotted points** because no answer was scored and no router selection was recorded. The held-out test was not loaded.

## Day 3 automatic dispatch

D3-17 accepts `model=auto` and dispatches the selected eligible tier through the existing nonstreaming or SSE path. Offline tests verify explicit-tier preservation, auto headers, trained-fallback failure semantics, ineligible frontier rejection, and streaming. The default Jev policy returns 503 here because its configured key/model/rates/caps and trained fallback artifact are absent; this is a deliberate closed state, not a successful live integration.

## Day 3 block 6 and handoff

D3-16 measured only fixed/random decision overhead on this Mac; the raw run ID and limits are in `EXPERIMENTS.md`. D3-17 integrated `model=auto` with an eligible-tier recheck, whole-request deadline, existing frontier reservation, SSE, and trace metadata. D3-18 freezes the implemented router configuration and evidence state in `config/day3-router.json` and `DAY3_HANDOFF.md`. The checkpoint offline suite passed 69 tests with one third-party Starlette deprecation warning. No paid decision or frontier call, training run, model answer, or held-out test evaluation occurred. All 18 Day 3 checkpoints have substantive local commits, though live/training portions remain blocked as described in the handoff.

Post-merge follow-up adds bounded validation decision collection and a calibration-report CLI. A local fixed-policy command produced one selection without a generation call; the matching calibration report correctly returned insufficient data. Jev decision rates now require an HTTPS source URL and effective date in addition to positive caps. These are additional substantive fixes after the 18 checkpoint commits.

The post-merge follow-up suite passed 72 tests with one third-party Starlette deprecation warning; raw output is `evidence/day3/mac-offline-20261029-followup.txt`.

## Day 4 block 1 — 2026-10-30 America/Toronto

D4-01 adds a typed Jev Noul judgment for whether one generated answer satisfies its request and applicable instructions; no benchmark reference is sent. D4-02 adds explicit acceptance and verification-failure outcomes, with no implicit acceptance. D4-03 adds a finite buffered small→medium→frontier cascade that records each generation and judgment attempt. Focused tests use controlled fixtures. No live Jev or generator call was possible at this checkpoint because credentials and Ollama are unavailable.

## Day 4 block 2

D4-04 composes explicit route-first, cascade-only, and route-then-verify hybrid modes. D4-05 introduces one cumulative request ledger for generation and Jev stages plus existing process admission guards; verified output remains buffered. D4-06 adds a validation comparison reader that matches accepted answer hashes and model/settings identity to independent Day 2 scores, and reports real end-to-end timing only from recorded executions. No complete real Day 4 execution records exist yet, so it has no validation quality result.

## Day 4 block 3

D4-07 reports verifier false acceptance, false rejection, wrong accepted fraction, coverage, and failures against independently scored validation answers. D4-08 adds an optional, pinned, local-files-only MiniLM encoder; no real model is installed. D4-09 adds a single-writer, checksum-validated FAISS persistence path with normalized cosine semantics. The current Mac venv lacks torch, sentence-transformers, NumPy, and FAISS, so embedding and native FAISS behavior remain unverified. Focused checks use fixture models/indexes only.

## Day 4 block 4

D4-10 hashes exact instructions, prior conversation, local namespace, generation settings, model/policy identities, and embedding revision into cache scope. D4-11 returns thresholded cosine candidates only after scope/freshness filtering; similarity is not answer validity. D4-12 asks a versioned Jev Noul applicability question for a scoped candidate and treats unavailable/malformed checks as a miss. Fixture tests confirm another scope's stored answer is never sent to Jev. There is no real embedding index or live Jev candidate check yet.

## Day 4 block 5

D4-13 gates insertion on accepted, fresh, compatible answers and provides eviction, invalidation, and reset. D4-14 adds 12 hand-authored grouped validation cases with answer-changing near misses. D4-15 reports retrieval coverage, accepted reuse, harmful reuse, exact-reference answer quality, failures, and known cost/latency separately by real or fixture origin. The current CLI preflight found zero real observations, so no cache threshold or quality result has been selected.

## Day 4 block 6 and handoff

D4-16 adds context/model/embedding drift, corrupt-index lock release, and verifier-outage regressions; earlier cache tests cover empty/restored indexes, namespace, expiry, and grouped near misses. D4-17 exposes optional buffered `route_first`, `cascade`, and `hybrid` execution with off/verified/experimental-similarity cache modes. It preserves legacy explicit-tier, auto, and SSE behavior under the default mode. Paid verification is gated by an explicit flag, configured Jev access, and positive cumulative caps. Offline HTTP fixtures verify cache-hit generation avoidance, candidate miss fallback, accepted-only insertion, escalation, and gates. D4-18 records the actual operating contract in `DAY4_HANDOFF.md`.

The final offline suite passed 99 tests with one third-party Starlette warning; raw output is `evidence/day4/mac-offline-20261030-1838.txt`. Doctor reported both Ollama tiers unreachable and frontier unconfigured in `evidence/day4/mac-doctor-20261030-1838.json`. No real Jev, generator, embedding, FAISS, or end-to-end performance check succeeded. There are 18 substantive Day 4 checkpoint commits after this handoff commit. The held-out test remains unused.

## Day 5 — 2026-10-31 America/Toronto

D5-01 through D5-18 have implementation commits on `day-five`, plus genuine follow-up fixes for locked image dependencies, paid-load cap interpretation, and short Locust raw events. The Day 5 gateway now has a nonroot ARM image, Compose and kind local deployment paths, process-level Prometheus metrics and Grafana dashboards, Jev circuit breaker and trained-router fallback boundary, bounded admission, and opt-in local availability failover. The load runner defines steady, spike, and soak schedules, but all three sustained real inference experiments remain pending because both native Ollama tiers are unavailable. No real Jev call, trained fallback inference, or paid call occurred.

The final offline Mac suite returned **119 passed, one Starlette deprecation warning, 0.92 seconds**; raw output is `evidence/day5/mac-offline-20261031.txt`. The ARM image built and passed a real container health check. Prometheus's Compose scrape target was `up`; a bounded request returned HTTP 502 and emitted a matching request/attempt metric. Grafana provisioned 14 panels, and all 17 PromQL expressions parsed against the running server. A named kind cluster ran two ready pods; its project Service returned `/v1/models` while one pod was deleted. The 40-request in-cluster API check observed **39 HTTP 200** and **one `URLError`**, with 4.8128 seconds of traffic; it did not call a model. The replacement reached readiness. Raw timeline: `evidence/day5/kind-pod-replacement-20261031.json`.

The two-request Locust wiring check ran for **1.884353 seconds** and observed **two HTTP 502 failures** against unavailable Ollama; it is explicitly shorter than the planned ten-minute steady run. The first attempt revealed stale periodic CSV data and `N/A` percentiles, so the reporter now preserves per-request raw events and flags the count mismatch. Evidence is in `evidence/day5/locust-smoke-*20261031T194858Z.*`; no real inference throughput claim follows from it. Jev outage/recovery and verifier fail-closed checks used controlled offline fixtures only. The remote CI workflow has not run.

The project kind cluster and Compose containers were stopped after checks; their project images and Compose monitoring volumes remain. At final check the Mac data volume had **8.3 GiB free** and Docker Desktop's daemon memory allocation was **8,321,372,160 bytes**. Backend networking from the actual container and pod failed with `Network is unreachable`; `kind doctor` reports `ConnectError` for both tiers and frontier unconfigured. The trained DistilBERT artifact, real verifier/cache thresholds, and held-out test remain untouched. See `DAY5_HANDOFF.md` for working commands and Day 6 gates.

## Day 6 — 2026-11-01 America/Toronto

The `day-six` branch adds source-pinned NVIDIA environment, synthetic workload, bounded benchmark, optional focused profiler, guarded one-factor candidate, repeated-run comparator, pre-test freeze/identity audit, composed-system coverage audit, cost-stage reconciliation, paired-group uncertainty helper, and a raw-audit coverage SVG. These tools were exercised with offline tests and the existing local evidence; **no Colab GPU, Nsight trace, vLLM run, serving optimization, or held-out evaluation occurred**. The freeze audit reports 1,500 train, 500 validation, 500 test manifest prompts, zero scored train/validation observations for each tier, and all required freeze fields missing. The test remains locked.

The fresh wheel installed in a separate Python 3.14 venv without CUDA. A local clean clone installed with the test extra, passed 127 offline tests with one third-party warning, and served `/healthz` as HTTP 200 on a temporary loopback port after a sandbox bind restriction was lifted for that check. Native Ollama was unavailable, so no bounded real model answer succeeded. The release draft, reproduction guide, provenance guidance, and portfolio notes are local only. See `TECHNICAL_REPORT.md`, `DAY6_REPRO.md`, and `DAY6_RELEASE_AUDIT.md` for limits and next steps.

## 2026-11-13 America/Toronto — first live local models

Native Ollama now serves `qwen2.5:1.5b` and `qwen2.5:7b`; `jev smoke` returned real answers for both tiers through the gateway, the first successful live generation in this project. A 10-prompt validation pilot scored zero because every math answer failed the strict answer-format parser. Full train/validation runs are paused on that open decision (`DECISIONS.md`). Docker must be running before code tasks can be scored. Frontier, Jev, DistilBERT training, Colab GPU and the held-out test are unchanged.


## 2026-11-16 — testing entry points

Added a Make-based local/CI entry point for the existing locked test extra: `make setup-test`, `make verify`, `make build`, and optional `make compose-config`. `make verify` compiles all project Python paths then runs the full offline pytest suite. Compose validation parses configuration only; it does not start services. Local verification used the existing Python 3.14.5 `.venv`: **141 passed**, with one third-party Starlette deprecation warning; syntax compilation and Compose configuration validation also passed. Raw pytest output: `evidence/testing/offline-suite-20261116.txt`. CI now uses the same setup, compile, test, and package-build targets. No live provider, paid API, model evaluation, or external service was used. `uv` is not currently on this Mac's PATH, so a fresh environment still needs uv installed before `make setup-test`; the existing `.venv` is already test-ready.

## 2026-11-19 — reconcile saved v2 model runs

The answer-format decision was implemented on 2026-11-13; the older note above saying evaluation was paused on that decision was stale. Ignored local evidence contains three v2 pilots, one complete 500-prompt small-tier validation set, and partial small-tier training results. The validation set has 220 math, 200 choice, and 80 code prompts; outcomes were 324 correct, 157 incorrect, and 19 parse errors. Strict format compliance was 250/500. The 500-row result file combines 479 prior checkpoint records and 21 records from a later invocation, so it is one complete compatible validation set but not 500 new calls from one run. A further 10-prompt CLI invocation reused saved checkpoints and made no new model calls.

The small-tier training run now covers all 1,500 train prompt IDs across math, choice, and code. It produced 991 correct, 453 incorrect, 54 parse-error, one persistent backend-error, and one sandbox-timeout evaluator-error outcome. Thus 1,444 rows have ordinary binary scores; the 56 remaining rows are not silently relabeled. The backend error for `mbpp:573` repeated across three attempts, including an exact-prompt retry. There is still no complete medium or frontier train/validation result set, and the held-out test remains untouched. Sanitized counts and immutable run IDs are in [the full small-tier training audit](../evidence/day7/small-train-full-audit-20261119.json); raw answers remain private under ignored `runs/`.

On 2026-11-19, `jev doctor` could not connect to either Ollama tier; frontier remains unconfigured. Raw report: `evidence/day7/mac-doctor-20261119.json`. No additional generation was possible in this session. Docker, Colab, paid provider access, Jev API access, and sustained serving experiments remain to be checked or supplied before their dependent work can run.

The installed Ollama server was started with an explicit `127.0.0.1:11434` bind. Both installed model digests were verified. A one-request availability smoke returned a correct response in 4.43 seconds; it is not a quality estimate. Full training coverage was then collected for the small tier, with a bounded recovery attempt for the two errors. See `evidence/day7/mac-local-eval-smoke-20261119.json` and `evidence/day7/small-train-full-audit-20261119.json`.

The evaluation CLI now distinguishes result rows restored from checkpoints from backend attempts and responses made in the current invocation. This prevents a resumed command from implying that restored answers were generated again. Focused summary/runner/checkpoint verification passed 10 tests; raw output: `evidence/testing/cli-summary-focused-20261119T1922-0500.txt`. A Docker daemon availability check also failed because its API socket was absent; see `evidence/day7/mac-docker-20261119.json`. No container was started.

Added repeatable `eval-run --task` filters so compatible math/choice runs can proceed independently of Docker-based code scoring. The filter runs before the maximum prompt count and preserves manifest order. Focused selection, summary, runner, and checkpoint checks passed 12 tests; `make verify` then passed 152 tests with one third-party warning. Raw output: `evidence/testing/offline-after-task-filter-20261119T2219-0500.txt`.

Added exact `eval-run --prompt-id` targeting for recovery of one unresolved row, with validation against the requested split/task and duplicate-ID rejection. Focused summary, selection, runner, and checkpoint tests passed 13 tests; raw output: `evidence/testing/prompt-id-filter-focused-20261119T2241-0500.txt`. The subsequent full `make verify` passed 153 tests with one third-party warning; raw output: `evidence/testing/offline-after-prompt-id-filter-20261119T2246-0500.txt`.

After the small-tier coverage run, a bounded medium-tier training evaluation began. It targets all 660 math and 600 choice prompts in the frozen train split, with a 1,260-request cap, a 2,887,016-token cap, 512 output tokens per request, concurrency one, and no retries. The pinned local model is `qwen2.5:7b`, digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`. An earlier progress snapshot recorded 310 math prompts (304 correct, 6 incorrect); the later overnight stop point below supersedes those interim counts. Raw answers stay in ignored `runs/`.

## Medium-tier overnight resume point — 2026-11-19 America/Toronto

The medium train math/choice run was stopped at the user's request after confirming 420 durable prompt checkpoints: math 409 correct, 10 incorrect, 1 parse error; choice 0 reached. The runner and loopback Ollama server are both stopped, and system memory free returned to 62%. The process exit was an interrupt while an evaluation task waited on the serial concurrency semaphore; completed checkpoint files remain intact under ignored `runs/day2-checkpoints/`. This is a partial train result, not a complete tier comparison. The exact run/model identity, limits, stop record, raw interrupt output, and copy-ready resume command are in [the stop audit](../evidence/day7/medium-train-stop-audit-20261119.json) and [Day 7 handoff](DAY7_HANDOFF.md).

## Day 8 — 2026-11-20 America/Toronto

Resumed the medium-tier train math/choice evaluation with the same local model, settings, request/token caps, and 420 checkpoints. The run returned all 1,260 unique train IDs: math 632 correct, 26 incorrect, 2 parse errors; choice 436 correct, 164 incorrect. It reused 420 checkpoints and made 840 new requests/responses, with no backend or evaluator errors. The small/medium paired train audit confirms identical prompt IDs and task/template/settings fingerprints; it is descriptive train evidence only. Full counts, paired outcome transitions, strict-format counts, observed latency, caps, and private result path are in [the medium math/choice audit](../evidence/day8/medium-train-math-choice-audit-20261120.json). Raw answers remain in ignored `runs/`.

Medium train code completed all 240 train IDs: 156 correct, 73 incorrect, 11 parse errors, and no backend/evaluator errors. Small/medium train code prompt IDs and fingerprints match. Across the full medium train split, all 1,500 prompts now have records: 1,224 correct, 263 incorrect, and 13 parse errors, yielding 1,487 binary scored labels. See [the code audit](../evidence/day8/medium-train-code-audit-20261120.json) and [the combined train audit](../evidence/day8/medium-train-full-audit-20261120.json). Training results remain descriptive and were not used to select a threshold.

The medium validation math/choice stage completed all 420 matching validation IDs: math 207 correct and 13 incorrect; choice 150 correct, 49 incorrect, and 1 parse error. It made 420 bounded local responses without backend/evaluator errors. The subsequent code stage produced records for all 80 code IDs: 45 correct, 29 incorrect, 5 parse errors, and one initially blocked `environment_error` for `mbpp:401`. A later diagnostic below supersedes that classification. Paired validation IDs/fingerprints match the small-tier results. Initial audit: [medium validation](../evidence/day8/medium-validation-full-audit-20261120.json); task details: [initial code audit](../evidence/day8/medium-validation-code-audit-20261120.json). The held-out test remains untouched.

Docker blocked the independent medium code stages. The Desktop UI process was present, but its daemon socket was unreachable; `docker desktop start` said it was already running, status could not be retrieved, and `docker desktop restart --timeout 120` failed to stop stale UI/helper processes. No container or cluster was started. Ollama was stopped at session close and system memory free was 76%. The exact blocker and next steps are in [the Docker evidence](../evidence/day8/mac-docker-blocker-20261120.json) and [Day 8 handoff](DAY8_HANDOFF.md).

After resuming, the stale Docker UI/helper processes were terminated and `docker desktop start --detach` brought up engine 29.6.2 (aarch64; 8,321,372,160 bytes assigned). The cached ARM image matched ID `sha256:60d9996b6a8a3689d36db740b49f4327be3be09a21122bd02fb8895abb38b50d`. Medium train code completed 240 prompts with no runtime errors; validation code produced all 80 prompt records with one unresolved environment error. The local validation comparison now has all 500 prompt IDs, but one code row remains unscored, so no threshold was selected. Recovery evidence: `evidence/day8/docker-recovery-20261120.json`.

The current pre-test freeze audit exposed a false positive: it treated the intentionally distinct math, choice, and code templates as mixed identities. The audit now requires a stable model/settings identity per tier and a stable template within each task, and accepts task-scoped template maps in freeze configuration. Its rerun reports no identity issues while preserving `ready_for_test=false`: the freeze fields are still missing and train/validation scored coverage remains incomplete for every tier. The held-out test was not used. Six focused freeze tests passed; evidence is in `evidence/day8/freeze-audit-before-task-template-fix-20261120.json` and `evidence/day8/freeze-audit-current-20261120.json`.

Re-ran the already saved `mbpp:401` response through the network-disabled Docker scorer, without a model request. The interpreter emitted `SyntaxError: invalid syntax`; the sandbox's stderr classifier missed that marker and mislabeled the code failure as an environment error. Added `SyntaxError` as a code crash, with six focused sandbox/scoring tests passing. The response now scores incorrect/0; medium validation outcomes are 402 correct, 92 incorrect, and 6 parse errors (494 binary scores). The full validation freeze audit now counts 494 scored medium prompts, reports no identity issues, and remains closed for missing freeze fields and incomplete coverage. Evidence: [scoring diagnostic](../evidence/day8/medium-validation-code-mbpp401-rescore-20261120.json), [reclassified code audit](../evidence/day8/medium-validation-code-audit-reclassified-20261120.json), [reclassified full audit](../evidence/day8/medium-validation-full-audit-reclassified-20261120.json), and [updated freeze audit](../evidence/day8/freeze-audit-after-mbpp401-rescore-20261120.json).

A validation-only paired-group bootstrap used 476 prompt IDs with binary outcomes from both local tiers. Medium minus small accuracy was +14.1 percentage points (95% bootstrap interval +10.5 to +17.6 pp), with task estimates +10.6 pp math, +17.6 pp choice, and +14.5 pp code. The seeded 2,000-repetition analysis was reproducible on a second run. It is prompt-weighted descriptive generator evidence, not a Jev routing result, selected threshold, or held-out estimate. See `evidence/day8/medium-validation-paired-group-bootstrap-20261120.json`.

Manifest `load(path, split='validation')` now validates only records belonging to the requested split, so a malformed held-out record cannot be instantiated during development evaluation. The explicit `load(..., 'test')` permission gate remains in place. Focused manifest, runner, and command-summary verification passed 11 tests; output is `evidence/testing/manifest-split-validation-focused-20261120.txt`.

Replayed the fixed-tier and seeded-random baselines on saved validation outcomes. Always-medium produced 402/500 correct completions (80.4%; 402/494 binary accuracy 81.4%); always-small produced 324/500 (64.8%; 324/481 binary accuracy 67.4%). Seeded random selected an unavailable frontier tier for 170 prompts; its observed 234/500 correct completions include the missing selections as not completed, with 322 binary outcomes and 8 parse errors among the 330 observed results. Charge data remains unknown. This is a local baseline comparison, not a routed policy or cost-quality conclusion. Full report: `evidence/day8/medium-validation-fixed-random-baselines-20261120.json`.

The local prompted-small router v1 then made all 500 validation decisions: it selected small for 250 and returned `RoutingError` for 250; all selected decisions chose small. Exact-ID diagnostics on one failed math and one failed choice prompt both reported `JSONDecodeError`. A disjoint 30-prompt train pilot for prompt v2 had 19 selections and 11 JSON decode errors (all 10 choice prompts failed, while 10/10 math and 9/10 code prompts selected small). V2 has not been evaluated on validation. The audit joins saved generator outcomes only for the 250 successful route selections and records the no-generation/unknown-error limits: `evidence/day8/prompted-small-audit-20261120.json`. The decision collector now supports explicit train or validation splits, exact prompt IDs, and safe wrapped-cause categories; focused tests passed.

After the D4/D5 changes, `make verify` compiled project Python paths and passed all 162 offline tests. The only warning is the existing Starlette `TestClient`/httpx deprecation; no live provider was invoked. Full output: `evidence/testing/offline-suite-day8-20261120.txt`.

The prompted-small router is now version 4: request text is encoded as quoted JSON data, the system instruction explicitly forbids answering the request, and the local OpenAI-compatible call asks Ollama for a JSON schema whose tier enum is restricted to currently eligible choices. The collector stores malformed completion text only in ignored private run records for diagnosis. Thirty disjoint train prompts (10 per task) selected small with no errors. A later 500-prompt validation run selected small on all 500, with no errors; matched saved small-generator results were 324 correct, 157 incorrect, and 19 parse errors. This outcome matches the always-small baseline, so v4 demonstrates reliable decision formatting but no routing lift. The decision run generated no answers and used no paid provider. Raw run hashes and task/latency/token summaries are in `evidence/day8/prompted-small-v4-audit-20261120.json`; the first validation attempt recorded 500 connection errors because the restricted shell could not reach Ollama. A later inference invocation could not save because the output path already existed, so its decisions are not part of evidence. The successful capped local run was captured under a fresh immutable run ID. After v4, `make verify` compiled the project and passed all 162 offline tests with one existing Starlette deprecation warning; output: `evidence/testing/offline-suite-day8-post-v4-20261120.txt`.

On 2026-11-21, the routing evaluator was corrected to reserve its exclusive output path before making any decision calls. A regression test confirms an existing output is preserved and rejected without invoking the router; four focused evaluator tests pass. This prevents repeating yesterday's uncaptured 500-call run when a destination collision occurs. Raw focused output: `evidence/testing/evaluate-output-collision-20261121.txt`.

The v4 prompted-router audit helper now has focused regression coverage for split/version identity, duplicate prompt IDs, task summaries, token accounting, and joins to saved outcomes. Both helper tests pass; raw output: `evidence/testing/prompted-router-audit-focused-20261121.txt`.

After D6-06/D6-07, `make verify` compiled all project Python paths and passed 165 offline tests in 0.82 seconds, with the same Starlette/httpx deprecation warning. No live model/provider was contacted. Output: `evidence/testing/offline-suite-day9-20261121.txt`.

D6-09 adds offline structural checks for the NVIDIA notebook. Both tests pass: code cells compile, serving is explicitly loopback-bound, baseline/profile runs are distinguished, and cleanup statements are present. This verifies notebook source only; no Colab cell, GPU, package install, or vLLM server was run. Evidence: `evidence/testing/day6-colab-notebook-focused-20261121.txt`.

The latest freeze gate must use the post-rescore audit: small has 1,444/1,500 binary train and 481/500 binary validation outcomes; medium has 1,487/1,500 and 494/500; frontier has none. There are no identity issues, but all six tier/split coverage requirements are short and all required freeze fields are absent, so `ready_for_test=false`. The earlier `freeze-audit-current-20261120.json` predates the `mbpp:401` correction; the latest evidence is `evidence/day8/freeze-audit-after-mbpp401-rescore-20261120.json`.

After D6-09/D6-10, `make verify` compiled the repository and passed 167 offline tests in 1.20 seconds, with the existing Starlette/httpx deprecation warning. No external compute, model, or provider was used. Output: `evidence/testing/offline-suite-day9-post-notebook-20261121.txt`.

The 2026-11-21 local preflight confirms Docker and both Ollama model files are installed, but neither a container nor an Ollama model is currently running/loaded. Memory free was 40%; no inference was started. Details and sandbox distinction: `evidence/day9/local-runtime-preflight-20261121.txt`.

A bounded local integration check succeeded on 2026-11-21: one 16-token-cap small-tier request traversed the loopback gateway to `qwen2.5:1.5b` and returned HTTP 200. The gateway and resident Ollama model were stopped afterward; no containers remain. It is a smoke test, not benchmark evidence. See `evidence/day9/small-gateway-smoke-20261121.txt`.

D6-14 makes the NVIDIA notebook stop its loopback vLLM server and close its log in a `finally` block, including when workload, benchmark, or profiling commands fail. The final cell checks shutdown. Two static notebook tests pass; no Colab runtime was executed. Evidence: `evidence/testing/day6-colab-notebook-cleanup-20261121.txt`.

After the one-request local smoke and notebook cleanup change, `make verify` compiled project Python and passed all 167 offline tests in 0.85 seconds, with the existing Starlette/httpx deprecation warning. Evidence: `evidence/testing/offline-suite-day9-post-cleanup-20261121.txt`.

D6-16 reconciles the release audit with the actual repository license and current evidence. The code/docs are MIT-licensed; benchmark/model/provider rights remain separate. The audit now reports exact local train/validation counts, v4's always-small result, 167 current tests, and the closed freeze gate. A current wheel build remains unverified because `uv` and `hatchling` are unavailable. Evidence: `evidence/day9/release-audit-reconciliation-20261121.txt`.

D6-17 attempted a current-revision wheel build with `make build`; it is blocked because `uv` is unavailable (`make: uv: No such file or directory`, exit 2). No wheel was produced and no package was installed from the network. Evidence: `evidence/day9/package-build-blocker-20261121.txt`.

D6-18 closes the 2026-11-21 work session at a local handoff, not project completion. See `docs/DAY9_HANDOFF.md` for D6-06 through D6-18, exact current verification, package-build blocker, and dependency gates for Jev/frontier, DistilBERT, Colab, and the held-out test.

D6-10 follow-up adds `scripts/make_progress_figures.py`, `make setup-figures`/`make figures`, pinned `requirements/figures.txt`, and seven offline tests for its data loaders. The loaders read only committed evidence and reject policy rows that do not account for every prompt. `make verify`: compileall plus 174 tests passed, one existing warning (`evidence/testing/offline-suite-day9-figures-20261121.txt`).

The generated figures are committed under `docs/figures/progress/` with a captioned gallery in `docs/FIGURES.md`, linked from the README. They restate existing evidence only; the commit-count panel reflects history at generation time.

On 2026-11-22, regenerated the engineering-progress chart from current Git history (199 to 200 local commits across 12 Toronto work days). The two independent renders matched byte-for-byte, and all nine PNGs were visually checked for layout. The seven evidence-loader tests pass. The chart is a history snapshot and can lag its own update commit. Evidence: `evidence/testing/progress-figures-reproducibility-20261122.txt`.

2026-11-22 packaging follow-up: built the current source as sdist and wheel using temporary `uv`/`hatchling`, installed the wheel and test extra into a fresh non-CUDA Python 3.14 environment, and passed `jev --help`, import, `pip check`, and all 174 tests. This resolves the current-revision package artifact/install verification gap; `uv` is still not on default PATH and `make build` was not rerun. Evidence and hashes: `evidence/day10/package-build-install-20261122.txt`. The held-out gate and real Jev/frontier, DistilBERT, and Colab prerequisites remain unresolved.

2026-11-22 Laya migration: user selected self-hosted Laya instead of hosted Jev as the default decision layer. Gateway configuration now defaults to a loopback-only Laya-compatible System One service with request/token caps and no API credential or USD charge; optional hosted Jev remains explicitly configured. Laya is pinned separately in `requirements/laya.txt`, keeping it and Torch out of the core install. The initial adapter review was fixture-only; upstream warns that typed-decision performance needs domain validation/fine-tuning. Safety/source review and setup: `docs/LAYA_SETUP.md`, `evidence/day10/laya-source-review-20261122.txt`.

2026-11-22 local functionality follow-up: added a repeatable `.env`/Make startup path and updated `jev doctor` to probe required loopback Laya health without contacting hosted Jev. Installed pinned Laya 0.5.2 and loaded its reviewed checkpoint in an isolated `.venv-laya`. `make doctor-local` saw Laya HTTP 200 and both Ollama model tags installed. One capped `model=auto` greeting routed through Laya to `qwen2.5:7b` and returned HTTP 200. Services were stopped and the generator unloaded afterward. `make verify`: compileall and 180 passed, one existing Starlette/httpx warning; `make compose-config` passed. This is one connectivity smoke only; no routing-quality evaluation, verification/cascade benchmark, held-out test, paid provider call, or remote CI occurred. Evidence: `evidence/testing/local-laya-gateway-smoke-20261122.txt`.

2026-11-22 Compose functionality follow-up: added a private CPU-only Laya Compose overlay with an explicit exact-service opt-in, persistent local checkpoint volume, ARM CPU-only PyTorch dependency, and `.dockerignore` exclusion for the native Laya venv. Built and launched both images; gateway and Laya health checks passed; gateway-container DNS to `http://laya:8000/health` returned HTTP 200. One capped auto-routing smoke returned `Hello!` from `qwen2.5:7b`. Containers were stopped and the named checkpoint volume retained. `make verify` passed compileall and 181 tests with one existing Starlette/httpx warning; both Compose configs parsed and `git diff --check` passed. Evidence: `evidence/testing/laya-compose-smoke-20261122.txt` and `evidence/testing/laya-compose-suite-20261122.txt`. This confirms local wiring only, not routing quality.

2026-11-23 active-runtime migration: the interactive path is now CLI-only, with Laya's Python `Router.predict()` embedded in-process and Ollama used only as the loopback text-generation backend. The old gateway server and separate Laya service are removed from the active package and setup. Historical reports and run evidence remain unchanged. Offline verification: 149 tests passed and `compileall` succeeded. After syncing the renamed package from `uv.lock`, `laya-gateway doctor` loaded the pinned typed-decisions checkpoint. PyTorch reported MPS unavailable and Laya used CPU. Both local Ollama tags returned `ConnectError`, so a full chat smoke could not run. The checkpoint also emitted an upstream warning that the `choice:11+` calibration value is outside its supported range; the app's route question has only two options, but this value still needs upstream/domain calibration review. Raw doctor output: `evidence/testing/native-laya-cli-doctor-20261123.txt`. This is functional setup evidence only, not a routing-quality result.

2026-11-24 DistilBERT readiness re-audit: the user chose to retain the existing three-tier, recorded-cost oracle. The selected real runs cover all 1,500 train prompts and 500 validation prompts for both local tiers with one shared settings fingerprint; the medium validation `mbpp:401` result uses the documented rescore. No frontier rows exist in `runs/`, and every selected local row has null `charge_usd`. Running the existing label preparation in memory produced 0/1,500 train labels and 0/500 validation labels (`incomplete` for every prompt because frontier is absent). The run is therefore not trainable under the chosen target. Do not substitute a two-tier proxy or assign zero to local capacity. Readiness evidence with source hashes: `evidence/day11/distilbert-three-tier-readiness-20261124.json`.

2026-11-24 DistilBERT environment preparation: installed the locked training/test extras into ignored `.venv-distilbert` and confirmed the training CLI loads. PyTorch 2.14.1 reports MPS unavailable, so this host would use CPU. No pretrained DistilBERT checkpoint was downloaded and no training started; valid three-tier labels and local capacity costs are still prerequisites. Environment output: `evidence/day11/distilbert-training-environment-20261124.txt`.


2026-11-24 virtual GPU training setup: prepared `notebooks/day3_distilbert.ipynb` with committed-source digest checks, a CUDA-preserving dependency path, strict three-tier recorded-cost label validation, the pinned DistilBERT model repository revision, reproducible training defaults, artifact inspection/reload metadata, and downloadable output. Updated the trainer to use the canonical Hugging Face model ID. Notebook syntax and archive/label flow have not been run in Colab; no GPU was provisioned and no training occurred. The current three-tier label audit remains 0 train and 0 validation labels, so the notebook will stop until genuine complete results and known comparable costs are available.

## Compile and Ruff cleanup — 2026-11-26 America/Toronto

Removed the unused imports and style findings reported in `scripts/`, `src/`, and `tests/`. `make compile` passed (`compileall` over `src load scripts tests`), and `git diff --check` passed. Ruff itself could not be rerun in this checkout because no Ruff executable is installed and `uvx` is unavailable; no test suite was run.

## Offline suite and Ruff after cleanup — 2026-11-28 America/Toronto

`uv` 0.13.10 is installed through Homebrew at `/opt/homebrew/bin/uv`; earlier "uv unavailable" notes reflected the restricted agent shell's PATH. `make setup-test` synced the locked test environment, and `make verify` passed compileall and **151 tests** in 0.49 seconds with no warnings. The CI lint command `uvx ruff@0.14.0 check --select E4,E9,F src/laya_gateway tests load scripts` reported all checks passed, closing the unverified Ruff step from the 2026-11-26 cleanup. No model or provider was used. Evidence: `evidence/testing/offline-suite-ruff-20261128.txt`.

## Native CLI chat smoke — 2026-11-28 America/Toronto

Run ID `native-laya-cli-chat-smoke-20261128`. `make laya-config` created `.env.laya` identical to the reviewed example (loopback Ollama, frontier disabled with zero caps), and `make setup-laya` synced `.venv-laya` from the lockfile. Outside the restricted shell, PyTorch 2.14.1 reports MPS available, and `make doctor-local` loaded the typed-decisions checkpoint on MPS and found both Ollama tags installed. `make chat` with `MODEL=small` and `MODEL=medium` returned real greetings; `MODEL=auto` returned a routing explanation truncated at the 256-token output cap. `laya-gateway smoke --tier auto` showed Laya selecting `medium` (`qwen2.5:7b`) in about 148 ms. This is the first successful end-to-end run of the current CLI-only runtime. Docker Desktop was started (engine 29.6.2), and the cached sandbox image ran a network-disabled container. These five bounded requests are connectivity evidence only, not routing-quality, calibration, or latency results. Docker and Ollama were left running for the next evaluation step. Evidence: `evidence/testing/native-laya-cli-chat-smoke-20261128.txt`.

## Laya choice routing evaluation — 2026-11-29 America/Toronto

Run ID `laya-choice-routing-20261129`. The native `laya-choice` router (Laya 0.5.2 `typed-decisions` on MPS, question `laya-routing-choice-v2`, small and medium eligible) collected decisions only; no answer was generated and Ollama was not called. A 30-prompt train pilot (10 per task) chose medium for all 30. All 500 validation prompts then produced decisions without errors: medium 499, small 1. All 1,500 train prompts produced 1,499 decisions; the remaining prompt (`mmlu:test:college_medicine:1246`) was not sent to Laya because the conservative one-token-per-byte admission estimate made neither 4,096-token tier eligible. Request/input caps were raised per command only; `.env.laya` is unchanged.

Joined to the saved, independently scored answers (with the documented `mbpp:401` rescore), Laya's validation routing gives 402 correct, 92 incorrect, and 6 parse errors, identical to always-medium (always-small: 324/157/19). P(medium) ranged from 0.497 to 0.710. It did not rank small-tier failures ahead of small-tier successes: validation AUC 0.478 (95% bootstrap 0.422–0.531), train AUC 0.467 (0.434–0.497), with no task above chance. A naive prompt-length comparator scored train AUC 0.547 (0.515–0.580). The descriptive same-share sweep stayed within ±4 correct of a random mix, and no threshold was selected. Median decision time after the first checkpoint load was about 85 ms (validation p95 137 ms; first decision about 5 s). The off-the-shelf checkpoint therefore provides no useful routing signal on this benchmark, consistent with upstream's warning that typed decisions need domain validation. The `laya-threshold` success-question path was not run: no collector exists for its probabilities, and threshold selection still needs known costs. The held-out test is unused. Evidence: `evidence/day12/laya-choice-routing-audit-20261129.json` and `evidence/day12/laya-choice-routing-runs-20261129.txt`.

## Laya success-question probe — 2026-11-29 America/Toronto

Run ID `laya-success-probe-20261129`. A new probe collector (`laya_gateway.routing.laya_success_probe`) asks exactly the `laya-threshold` router's per-tier success questions and chooses no tier. It scored 30/30 pilot, 500/500 validation, and 1,499/1,500 train prompts; the remaining train prompt is the same context-admission exclusion. No answer was generated. Median time was about 176 ms per two-question decision on MPS.

The result is negative. On validation Laya rated small above medium on 482/500 prompts, but medium answered 402 correctly and small 324. Mean predicted success was 0.551 small and 0.511 medium, against observed rates of 0.648 and 0.804. Brier was 0.244 small and 0.247 medium, worse than constant base rates of 0.228 and 0.158, with ECE 0.120 and 0.293. Success AUC was 0.418 (0.364–0.473) small and 0.412 (0.353–0.470) medium; train was 0.452 and 0.359. The below-chance overall values come from task mix: code prompts receive the highest predicted success, while small is weakest on code. Within each task the intervals include 0.5. The descriptive laya-threshold sweep did worse than a same-share random mix at every small share, so no threshold was selected. Together with the choice result, the off-the-shelf Laya checkpoint provides no useful routing or success signal on this benchmark. Evidence: `evidence/day12/laya-success-probe-audit-20261129.json` and `evidence/day12/laya-success-probe-runs-20261129.txt`.

## Laya-versus-Jev research note — 2026-11-29 America/Toronto

After both Laya routing paths returned no signal, published sources were reviewed. Laya matches Jev's interface but not, on current evidence, its zero-shot decision quality. Laya's own benchmark puts its base checkpoints below the majority-class baseline and attributes all capability to fine-tuning. Jev's quality on this task is unmeasured because it was never run here. Fine-tuning Laya, Laya's newer example-learning engine, a capped Jev comparison (paid, and in conflict with the current Jev-removal instruction), and other open-weight decision models are listed as options; none was started. Sources visited and failed are recorded in `docs/LAYA_VS_JEV.md`.

## Laya open example-learning (vega fit) — 2026-11-30 America/Toronto

Run ID `laya-vega-fit-20261130`, executed in an isolated `.venv-laya-vega` (laya 0.5.7, vegaml 0.20.2; the project lock and `.venv-laya` are unchanged). Pinned Apache-2.0 models: `nandakishorm/vega-U` @ 3243ade3 and `Qwen/Qwen3.5-0.8B` @ 2fc06364, with the reader weights SHA-256 verified. The Hugging Face Xet CDN returned 403 and ordinary downloads reset during Mac sleep, so a resumable curl script fetched the reader. The experiment scored validation zero-shot, then fit Laya's open per-question logistic heads on 1,498 train outcomes (1,124 fit, 374 calibrate), then scored validation again. No generation call was made and the test split was unused. Compute time was 4 s load, 263 s zero-shot, 1,102 s fit, and 119 s fitted scoring; wall time was 4 h because the Mac slept, and a `caffeinate` assertion held it awake from 11:42.

Zero-shot, the vega engine had no signal: validation success AUC 0.493 for small and 0.502 for medium, mean predicted success 0.30 against observed 0.65 and 0.80, and Brier worse than base rate. The fitted heads produced the project's first useful local routing signal. Small-success AUC was 0.694 (0.643–0.739), with 0.66–0.70 within each task; medium-success AUC was 0.763 (0.704–0.819). The prompt-length comparator was 0.49. The heads ranked medium above small on 448/500 prompts. Calibration is mixed: the small head was compressed by temperature 20 (Brier 0.240 against base 0.228), while the medium head beat its base rate (0.151 against 0.158). Routing the top-rated share to small gained 2.2–9.2 correct answers over a same-share random mix at every share (371 against 363 at 50%). That remains far below the hindsight ceiling of 420 and below always-medium (402) once more than 10% goes to small. Median decision time was 225 ms on MPS. This is a single fit run; no operating point is selected and the CLI is unchanged. Evidence: `evidence/day13/laya-vega-fit-report-20261130.json`, `evidence/day13/laya-vega-engine-audit-20261130.json`, `evidence/day13/laya-vega-fitted-audit-20261130.json`, and `evidence/day13/laya-vega-fit-runs-20261130.txt`.

## Laya vega cached-feature head sweep — 2026-11-30 America/Toronto

Run ID `laya-vega-sweep-20261130`. The repo now has a repeatable vega training path, described in `docs/LAYA_VEGA_TRAINING.md`:
- a hashed environment lock (`requirements/laya-vega.txt`, matching the working venv exactly, 43 packages);
- a resumable, hash-verified model fetch (`scripts/fetch_laya_vega_models.sh`);
- a one-pass feature cache (`scripts/laya_vega_features.py`, 480 s for 2,000 prompts × 2 questions on MPS);
- a train-only head sweep (`scripts/laya_vega_head_sweep.py`, under 4 minutes on CPU);
- Make targets for each step.

Two cache bugs were fixed first: stray newlines in `refs/main` broke offline loading, and the fetch script's size check read symlink sizes.

The sweep chose k=16, l2=0.01 for both questions by out-of-fold train log loss; L2 ≥ 10 diverges in vegaml's fixed-step optimizer and is now rejected. On validation, scored once per head, the train-selected head was the best calibrated (ECE 0.036/0.024) but ranked worse within tasks: small AUC 0.695 overall but math 0.53 and code 0.58. Its routing lift was only +1 to +4 correct over random. vegaml's default head (k=128), refit on all 1,498 train rows with an out-of-fold temperature, was best on validation:
- small AUC 0.754 (0.707–0.796) and medium AUC 0.779 (0.720–0.833);
- Brier 0.188 and 0.128, both better than base rates of 0.228 and 0.158;
- ECE 0.047 and 0.055;
- 462/500 tiers ordered correctly;
- +8.6 to +10.4 correct over a same-share random router at 20–50% small.

It still falls short of the hindsight ceiling of 420 and of always-medium (402). Choosing the reference head on this evidence would make validation a selection set. No head or operating point is adopted and the CLI is unchanged. Evidence: `evidence/day13/laya-vega-sweep-20261130.json`, `evidence/day13/laya-vega-{tuned,reference}-audit-20261130.json`, and `evidence/day13/laya-vega-sweep-runs-20261130.txt`.

## Router comparison on the pre-registered metric — 2026-11-30 America/Toronto

The router goal and evaluation were reframed and fixed in advance (`docs/DECISIONS.md`, commit 7e35e96): an open-source, free router that users run to keep prompts off their own paid frontier API when a cheaper model will answer correctly. The metric is keep-on-cheaper-model risk–coverage (AURC); hyperparameters are selected by out-of-fold AURC on train only; validation is scored once.

Two open candidates were built and selected under that rule. The first is Laya's vega heads on cached Qwen3.5-0.8B features (selected small k=32/l2=0.1, medium k=64/l2=0.01). The second is a fine-tuned DistilBERT (Apache-2.0, pinned revision) with two success outputs, selected at lr 2e-5 and 3 epochs. DistilBERT training took 24 min of cross-validation plus 2 min for the final fit on MPS.

On validation the two are statistically tied:

| Validation | Vega heads | DistilBERT |
|---|---|---|
| Keep-on-small AURC | 0.207 (0.165–0.252) | 0.233 (0.180–0.283) |
| Keep-on-medium AURC | 0.079 (0.056–0.105) | 0.076 (0.052–0.105) |
| Keep-on-medium AURC skill | 0.67 | 0.68 |

The zero-shot routers and the prompt-length comparator score 0.19–0.25 on keep-on-medium AURC, with no skill.

Thresholds were picked on train out-of-fold predictions and applied unchanged to validation.
- **90% kept-accuracy target.** DistilBERT keeps 72.2% of prompts on the local 7B at 91.4% accuracy and escalates 27.8%. Vega keeps 69.8% at 90.3%; its cascade uses small for 9.4% at 87.2%, so local accuracy is 88.8%.
- **95% target.** Both keep about 43–44% at 93.6–94.4%, slightly short of the target.

DistilBERT never finds a train-supported small-tier threshold, so the small tier rarely helps at these targets.

Serving cost differs sharply. DistilBERT takes about 10 ms per prompt on MPS with a 268 MB model. Vega takes about 0.25 s for two questions, with a 1.8 GB download and about 3.2 GB of memory. For comparison, warm local generation takes 1.49 s (small) and 3.65 s (medium) on average.

Quality on escalated prompts depends on the user's frontier model, which was not measured. The held-out test has not been read; freezing one router and its operating target needs user confirmation per the pre-registration. Evidence: `evidence/day13/router-risk-coverage-20261130.json`, `evidence/day13/router-threshold-transfer-20261130.json`, `evidence/day13/distilbert-success-sweep-20261130.json`, `evidence/day13/laya-vega-sweep-aurc-20261130.json`, and `evidence/day13/router-comparison-runs-20261130.txt`.

## DistilBERT router in the CLI — 2026-11-30 America/Toronto

At the user's direction, the CLI now routes with the open DistilBERT keep-or-escalate router by default (`LAYA_GATEWAY_ROUTER_POLICY=success-cascade`; `docs/ROUTER.md`). `scripts/export_success_router.py` packaged run `distilbert-success-sweep-20261130` as `runs/success-router-20261130`, recomputing thresholds from train out-of-fold predictions; they match the transfer report: target 0.90 gives medium ≥ 0.671, target 0.95 gives medium ≥ 0.916.

The model trained under Transformers 4.57 gives identical outputs under the CLI environment's 5.24. Real local runs succeeded:
- `doctor` loaded the router on MPS, confirmed it was trained for the configured models, and reported the frontier disabled.
- `route` kept arithmetic and coding prompts on the 7B (P = 0.74 and 0.70) and flagged a twin-prime-conjecture prompt for escalation (P = 0.64). With no frontier configured, it kept that prompt on the 7B and said so.
- `chat --show-route` routed "What is 7 times 8?" to the 7B, which answered 56.

Frontier escalation (budget reservation and bearer key) is covered by offline mock-transport tests only, because no frontier key is configured. 190 offline tests pass. The held-out test remains unread, and router estimates for free-form, non-benchmark prompts are untested. Evidence: `evidence/day13/cli-router-smoke-20261130.txt`.

## Terminal chat UI — 2026-11-30 America/Toronto

`make ui` / `laya-gateway ui` opens a full-screen terminal chat (Textual 8.2.8, MIT, optional `ui` extra) that routes every message with the active router.
- Each reply shows a route badge and streams its answer. The status bar tracks router, target, frontier, sticky tier and turns kept local.
- Commands: `/model`, `/target`, `/why`, `/stats`, `/clear`, `/help`, `/quit`.
- The logic lives in `laya_gateway.ui.session` and is tested without a terminal. A headless Textual test drives the real app widgets.

A real headless run with the DistilBERT router and Ollama routed "What is 15% of 240?" to the 7B (P = 0.793, answered 36). The follow-up "Now double it." stayed on the 7B with context and answered 72. A real `make ui` launch in an emulated terminal reached the ready state.

Two defects surfaced only in real runs and were fixed: torch could not load once Textual owned the terminal, so the router now loads first; and Textual draws on stderr, so the Make target no longer redirects it.

The `ui` extra moved `vegaml` from 0.19.0, which had been removed from the PyPI index, to 0.20.5; the Laya choice path still works. Decision latency inside the UI is 125–309 ms, not investigated. Evidence: `evidence/day13/router-chat-ui-smoke-20261130.txt`.

## Everyday-prompt router labels — checkpoint, 2026-11-30 20:01 America/Toronto (paused)

The benchmark-trained router sent "hello" to the 7B and kept nothing on the small model. Its scores on everyday prompts were nearly flat: P(small) 0.50–0.65, P(7B) 0.63–0.81 for greetings and proofs alike. The pipeline for an everyday training set is built and tested, and its adoption rule is pre-registered (see `docs/DECISIONS.md` and `docs/EVERYDAY_ROUTER_DATA.md`). Labeling was paused at the user's request.

| Stage | Progress at pause | File (git-ignored) |
|---|---|---|
| Manifest | 1,206 prompts (849 train / 178 validation / 179 test) | `runs/everyday-manifest-20261130.jsonl` |
| Small answers (qwen2.5:1.5b) | 577 / 1,206 | `runs/everyday-answers-small-20261130.jsonl` |
| 7B answers (qwen2.5:7b) | 30 / 1,206 (pilot) | `runs/everyday-answers-medium-20261130.jsonl` |
| phi4:14b grades | 60 / 2,412 (pilot) | `runs/everyday-judgments-20261130.jsonl` |
| Labels, retraining, comparison | not started | — |

**Measured so far:**
- In the pilot (30 prompts), the judge passed 15 small and 23 7B answers.
- Throughput on this Mac: 1.4 s per small answer, 7.0 s per 7B answer, and 8.0 s per grade.
- 11 of 30 small and 17 of 30 7B pilot answers reached the 256-token CLI cap.
- The current router, checked through the new evaluator, reproduces benchmark validation exactly: 72% kept on the 7B at 91.4% kept accuracy, 0% on small. On the probes, "thanks!" would escalate to a frontier model.

No result for a retrained router exists yet.

**Resume:** run `make everyday-label` (about 7.5 h awake; it skips finished answers and grades). Then run `make distilbert-everyday`, `make export-everyday-router`, and `scripts/everyday_router_eval.py` with `--router current=runs/success-router-20261130 everyday=runs/success-router-everyday-20261130`. Prerequisites: Ollama running with `qwen2.5:1.5b`, `qwen2.5:7b` and `phi4:14b`, which is already pulled. Every phase appends as it goes; an interrupted line at the end of a file is dropped and redone.

## Everyday labels split between the Mac and Colab — 2026-12-02 America/Toronto

At the user's request (option B), only answering stays on the Mac. Grading and retraining move to a Colab GPU. The split is pre-registered in `docs/DECISIONS.md` (2026-12-02), and the workflow is in `docs/EVERYDAY_ROUTER_DATA.md`.

What changed:
- `everyday_label.py judge` gained `--workers` (parallel requests) and `--host`. Both are recorded in every grade row.
- `scripts/everyday_colab.py` packs a bundle with a SHA-256 for every file, and imports results without overwriting existing files.
- `notebooks/everyday_colab.ipynb` checks Ollama version and judge digest parity with the Mac and applies a 54/60 pilot agreement gate. It grades resumably on Drive and retrains on CUDA.
- New Make targets: `everyday-answers`, `everyday-colab-bundle`, `everyday-colab-import` and `everyday-router-eval`.
- `make verify` passed 216 tests (1 skipped), and the CI Ruff command passed.

Current state:
- Mac answering resumed at 11:36 and is running in the background. Small reached 827/1,206 at 11:42 (1.5 s per prompt); the 7B comes next, with about 1,176 to go at about 7 s each.
- The bundle tool refuses to pack until every answer exists. The Colab notebook has not been run.
- No grades, labels or retrained router exist yet.

### Mac answers complete and Colab bundle built — 2026-12-02 13:59 America/Toronto

Both local models have now answered the everyday manifest (1,206 prompts) on the Mac:

| Model | Answered | Hit the 256-token cap | Mean time per answer |
|---|---|---|---|
| `qwen2.5:1.5b` | 1,205 | 451 | 1.73 s |
| `qwen2.5:7b` | 1,206 | 636 | 6.52 s |

The 7B run (1,176 prompts) took 11:58–13:58. One prompt, `everyday:dolly:6696` (validation), fails deterministically on the 1.5B: Ollama's token repeat limit returns HTTP 500. It is left out of the labels; see `docs/DECISIONS.md`.

`make everyday-colab-bundle` wrote `runs/everyday-colab-bundle-20261130.zip` (2.0 MB, git-ignored; SHA-256 `f1d9be3a6090a5aa036ba7ba7499afc58c535dce910d602fbad9dc362ce29ee9`). It was built from source revision `5f903a6` and records Ollama 0.40.16 with the three model digests.

Next step: run `notebooks/everyday_colab.ipynb` on a Colab GPU. It has not been run yet, and no grades, labels or retrained router exist.

## Everyday router: Colab grading, retraining and pre-registered evaluation — 2026-12-03 America/Toronto

The notebook ran on a Colab T4:
- **Agreement gate:** passed, with 57 of 60 pass/fail outcomes agreeing (54 required).
- **Grading:** all 2,411 answers graded in 1.9 h.
- **Labels:** 849 train and 177 validation prompts, with test labels kept separate.
- **Retraining:** 33 min.

The results zip was imported by hash, and `make export-everyday-router` and `make everyday-router-eval` both ran on the Mac.

The everyday router ranks everyday prompts far better than the current router: mean AURC 0.220 vs 0.404. On benchmark validation it is slightly better: 0.149 vs 0.154. Under the pre-registered rule it is **not adopted**, because at the 0.90 target it still keeps no prompt on the small model. The CLI default is unchanged.

Details: `docs/EXPERIMENTS.md`, 2026-12-03. The held-out test, including the everyday test labels, remains unread. Any follow-up to get prompts kept on the small model is a new experiment and needs its own pre-registration.

### Everyday router is now the CLI default (user decision) — 2026-12-03

The user chose to override the pre-registered rule; see `docs/DECISIONS.md`. `config/laya.env.example` and `.env.laya` now point to `runs/success-router-everyday-20261130`, and `docs/ROUTER.md` reports its validation figures.

Real local checks with the new default:
- `make doctor-local` loaded it on MPS and confirmed it was trained for `qwen2.5:1.5b`/`qwen2.5:7b`. Its 0.90 thresholds are small 0.822 and medium 0.773; frontier is disabled.
- `make route` kept "hello", "thanks!" and "What is 7 times 8?" on the 7B, with P(medium) 0.89–0.91. It flagged a graduate-level quantum entanglement prompt for escalation (P(medium) 0.556) and kept it on the 7B because no frontier model is configured.
- `make chat` answered "thanks!" through the 7B.

No prompt stays on the 1.5B at this target.

## Optional web access — 2026-12-03 America/Toronto

Qwen can now get current information through Ollama's hosted web search and fetch APIs. The user provides the key. Design, setup and limits are in `docs/ROUTER.md` ("Web access") and `docs/DECISIONS.md`.

What was built:
- `laya_gateway.web`;
- web settings in `config/laya.env.example`, with a key placeholder in `.env.laya`;
- `chat --web/--no-web` and `make chat WEB=1`;
- a `web` field in `route` and a `web` section in `doctor`;
- `/web` in the terminal chat, with a route-badge marker and source lists.

`make verify` passed 240 tests (1 skipped).

Real local checks without a key:
- `doctor` reports web unavailable with `api_key_set: false`.
- `route` reports `would_use: "fresh"` for "weather in Toronto today".
- `chat --web` explains the missing key and answers from the model's own knowledge. The 7B said the latest Ollama release was "in early 2023", which shows the gap web access addresses.

No request has reached ollama.com yet. A real search needs the user's key in `.env.laya`.

### First real web requests — 2026-12-03

With the user's key in `.env.laya`, `doctor` reported web available. One real `web_search` and one `web_fetch` request to ollama.com both returned **HTTP 402**: "Add usage credits to use web search, or subscribe". So this account has no free web-search allowance, contrary to Ollama's documentation.

The CLI previously showed this only as "HTTP 402". It now names the cause and links to the plans page. No web result has reached a model yet. Real web access needs Ollama credits or a subscription, or a different search provider.

## Web access through a local SearXNG — 2026-12-03 America/Toronto

At the user's request, the Ollama-backed web search was removed. Its module, tests, key settings and the key in `.env.laya` are gone. It was replaced by a self-hosted SearXNG plus a page reader that runs on this machine (`docs/DECISIONS.md`, `docs/ROUTER.md` "Web access").
- **Setup:** `make web-up` starts it and `make web-down` stops it.
- **Tests:** `make verify` passed 252 tests (1 skipped), and Ruff passed.

Real checks:
- **SearXNG:** became healthy on loopback, using about 124–146 MB and under 1% CPU while idle. A JSON search returned 51 results from Brave, Google CSE and DuckDuckGo; Bing gave a connection error.
- **doctor:** reported `searxng_running: true`, `available: true`.
- **Search answer:** `make chat PROMPT='What is the latest Ollama release?'` searched (5 results, 1 page read). The 7B answered "v0.40.19", citing GitHub releases, in about 15 s including router load. Without web it had said "early 2023".
- **Fixed during the checks:** Brave returned host-less redirect links (`http:///go/...`), which appeared as broken sources. They are now dropped.
- **Link answer:** a question with a Wikipedia link was answered from that page alone.

Not measured: answer quality across many questions, and keyword-trigger precision.

Note: while removing the old key, a failed redaction printed the Ollama API key in this session's local tool output. The user was told to revoke it at ollama.com.

### `make ui` manages SearXNG — 2026-12-03

At the user's request, `make ui` now runs `scripts/ui_with_web.sh`:
- **Start:** SearXNG starts before the chat and is health-checked.
- **Stop:** the container is removed when the chat ends. The exit traps cover INT, TERM and HUP, as well as a normal exit.
- **Left alone:** an instance that was already running before the chat.
- **Docker down:** the chat opens without web access.
- **Web off:** SearXNG is not started.

`tests/test_ui_with_web.py` runs the real script with stand-in docker, curl and chat commands. It covers start/stop order, exit-status pass-through, a killed chat, web off, an already-running instance, Docker down and a failed start, plus the secret file's mode 600. `make verify` passed 258 tests (1 skipped).

Real runs:
- **Ctrl+C:** `make ui` in a pseudo-terminal reached "Ready." in 5.8 s with SearXNG running. Ctrl+C (Textual's quit key) printed "Stopping SearXNG…", and no container remained.
- **Closing the terminal:** closing the pseudo-terminal from Python did not deliver a hang-up, so the chat kept running. Sending SIGHUP to the chat's process group, which a real terminal sends when its window closes, removed the container, and all chat processes exited.

### Web triggers widened after "it never searches" — 2026-12-03

The user reported that web access did nothing. A real `make ui` session showed a triggered search working: "weather in Toronto today" gave 5 results and today's weather. Of 13 typical questions, though, the keyword trigger missed 9, including "search up …" and "look up …".

Changes (`docs/DECISIONS.md`): lookup wording counts as a request, there are more time-sensitive keywords, an `always` mode, a second try with search after an out-of-date answer, and a prompt that tells the model the results are newer than its training. `make verify` passed 264 tests (1 skipped).

Real session turns (router, SearXNG, `qwen2.5:7b`):

| Question | What happened | Time |
|---|---|---|
| "who won the super bowl?" | searched; answered Seahawks over Patriots 29–13 in Super Bowl LX, cited | 6.3 s |
| "search up the ollama github" | searched (asked in words); github.com/ollama/ollama | 8.1 s |
| "what are the specs of the M5 MacBook Pro?" | first answer invented M1 specs "as of my last update"; searched and answered from Apple's spec page | 26.1 s |
| "who is the ceo of openai?" | searched; Sam Altman, cited from Wikipedia | 3.3 s |
| "hello" | no search | 0.5 s |

### Chat crash on clicking a code block — 2026-12-03

The user hit a crash in `make ui`: Textual 8.2.8 raised `AttributeError: 'NoneType' object has no attribute 'region'` in `Screen._forward_event`. A mouse press had started a text selection on a Markdown code block (`#code-content`) whose parent was already gone. The `make ui` wrapper still removed SearXNG.

Fixes:
- **Append-only streaming:** answers stream through `Markdown.get_stream`, so code blocks are no longer rebuilt on every chunk.
- **Safety net:** `ChatScreen` drops a press that hits this upstream error instead of closing the chat.
- **Second-try display:** the second answer of an out-of-date retry had shown both answers' text in one widget. It now gets its own.

Textual 8.2.8 is the latest release, so there was no upgrade to take.

Checks:
- **Unit test:** reproduces the exact state. Textual's own screen raises; the chat's screen does not, and the app keeps running.
- **Headless tests:** a streamed code answer arrives intact, and a replaced answer and its searched answer render as two answers.
- **Live session:** a real `make ui` received 6,120 and then 3,375 real mouse clicks over the answer area, during and after streaming, without crashing. Ctrl+C then removed SearXNG.
- **Real model:** a code answer from `qwen2.5:7b` arrived complete, with both code blocks rendered.
- **Suite:** `make verify` passed 267 tests (1 skipped).

The original crash was not reproduced with simulated clicks, either headlessly or in the live session, so its exact timing is not confirmed.

## vLLM T4 benchmark notebook — 2026-12-04 America/Toronto

The user wants one measured vLLM throughput or latency figure. `notebooks/vllm_t4_benchmark.ipynb` measures it on a free Colab T4 with vLLM's own `vllm bench serve` client, using `Qwen/Qwen2.5-1.5B-Instruct` in float16 and optionally the 7B AWQ model (`notebooks/README.md`).

Choices:
- **Version:** vLLM 0.33.0 is pinned because its GPU install docs list compute capability 7.5 (T4) as supported. The latest release on PyPI is 0.34.0.
- **Older notebooks:** `day1_vllm.ipynb` and `day6_nvidia.ipynb` pinned vLLM 0.18.0 as an unverified starting point and need a source-archive upload. They are kept as historical artifacts.

Tests:
- static checks: loopback only, float16, pinned revision, `--ignore-eos`, raw results saved, server stopped in `finally`;
- an offline run of the summary cell on fake vLLM results.

**Nothing has run on a GPU yet.** This session cannot allocate Colab or drive a browser, so no throughput or latency figure exists until the user runs the notebook.

### First measured vLLM numbers (Colab T4) — 2026-12-04 America/Toronto

The user ran `notebooks/vllm_t4_benchmark.ipynb` on a free Colab T4. Their first attempt opened `day1_vllm.ipynb` without a GPU runtime, which failed on a missing `nvidia-smi`.

Both models served and measured cleanly, with 440/440 requests completed:

| Model | 16 concurrent | Single request |
|---|---|---|
| Qwen2.5-1.5B-Instruct (float16) | 605 output tok/s | 64 tok/s |
| Qwen2.5-7B-Instruct-AWQ | 252 output tok/s | 39 tok/s |

Full table, conditions and limits: `docs/EXPERIMENTS.md`. Raw results and logs are in `evidence/colab/vllm-t4-20261205T041550Z/`, and the portfolio statement was updated. The Day 6 optimization comparison is still not run.
