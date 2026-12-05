# Observed environments

## Local toolchain — 2026-11-28 America/Toronto

`uv` 0.13.10 (Homebrew, `/opt/homebrew/bin/uv`) is installed and on the user's PATH; `make setup-test` and `make setup-laya` both synced from `uv.lock` without changes. The project `.venv` passed the offline suite. Ruff 0.14.0 ran through `uvx`. Evidence: `evidence/testing/offline-suite-ruff-20261128.txt`.

## Native CLI runtime — 2026-11-28 America/Toronto

Outside the restricted agent shell, `.venv-laya` PyTorch 2.14.1 reports `mps_built=True` and `mps_available=True` on macOS 27.2.1, and Laya used MPS. Earlier MPS-unavailable reports (2026-11-23 Laya doctor, 2026-11-24 DistilBERT preflight) came from the restricted shell and should not be read as a hardware limit. Ollama.app served on loopback; `ollama ps` showed `qwen2.5:1.5b` at 1.2 GB and `qwen2.5:7b` at 4.8 GB, both 100% GPU at 4,096 context, with only one resident at a time. Docker Desktop engine 29.6.2 started with 8,321,372,160 bytes assigned; sandbox image ID `60d9996b6a8a` is cached. Free disk: 70 GiB. Evidence: `evidence/testing/native-laya-cli-chat-smoke-20261128.txt`.

## DistilBERT training preflight — 2026-11-24 America/Toronto

Created the ignored `.venv-distilbert` from the locked `test` and `training` extras. It imports Python 3.14.5, PyTorch 2.14.1, Transformers 4.57.6, Datasets 4.8.5, and Accelerate 1.15.0; the training module CLI help succeeds. PyTorch reports MPS unavailable, so this environment would train on CPU. No base checkpoint was downloaded and no training began because the selected three-tier labels are unavailable. Exact output: `evidence/day11/distilbert-training-environment-20261124.txt`.

## Native Laya CLI migration — 2026-11-23

The active command-line workflow embeds Laya 0.5.2 directly and selects its pinned typed-decision checkpoint. A direct prediction selected `small` for a synthetic choice prompt; this did not call Ollama or establish routing quality. The synced `.venv-laya` now includes the CLI, test extra, and Laya/PyTorch dependencies. Doctor loaded the checkpoint but PyTorch reported MPS unavailable and Laya used CPU; both Ollama tags returned `ConnectError`. No external service was started. Exact console output is `evidence/testing/native-laya-cli-doctor-20261123.txt`.

## Maintenance verification — 2026-11-17

The existing `.venv` on the Mac used Python 3.14.5. `make verify` passed source compilation and 149 offline tests; its raw output is preserved at `evidence/testing/maintenance-offline-20261117.txt`. The focused Ruff command added to GitHub Actions was not executed locally because `uv` and `ruff` are unavailable on PATH. No external services, model endpoints, containers, or GPU were used for this maintenance check.

## Mac preflight, 2026-10-27 America/Toronto

Observed via `system_profiler`, `sw_vers`, `df -h .`, and PATH checks: MacBook Pro Mac15,6; Apple M3 Pro (11 CPU cores); 18 GB unified memory; macOS 26.5.2 (25F84); 18 GiB available on a 460 GiB data volume (96% used). Python 3.14.5 and Docker CLI 29.6.2 are present. `uv`, `ollama`, and `kind` are absent from PATH; `kubectl` is present. `sysctl hw.memsize` was blocked by the sandbox, so the memory value is from `system_profiler`. No serial number, UUID, or username is retained here.

Model candidates after memory and disk review: native Ollama `qwen2.5:1.5b` (listed 986 MB) and `qwen2.5:7b` (listed 4.7 GB). These are download sizes, not measured residency. With only 18 GiB free disk and 18 GB unified memory, concurrent loaded models plus future services require profiling; no simultaneous-residency claim is made. Sources: https://ollama.com/library/qwen2.5 and https://docs.ollama.com/macos (consulted 2026-10-27).

## Colab preflight

`notebooks/colab_preflight.py` records Python, platform, NVIDIA GPU memory/driver, and CUDA compiler on the actual notebook host. It has not been run in Colab. GPU type, memory, quota, and package compatibility remain unknown. Mac results never substitute for Colab checks.


## Day 2 Mac checks, 2026-10-28 America/Toronto

Docker Engine 29.6.2 was reachable under authorized socket access. The pinned Python 3.12.7 slim Bookworm image was pulled and used for four controlled sandbox fixtures; its observed digest is recorded in `DAY2_HANDOFF.md`. The local project venv is Python 3.14.5; optional DuckDB 1.5.6 read pinned Parquet source files. Ollama was not reachable even outside the restricted shell sandbox; frontier credentials/model were not configured. No Colab runtime was available.

## Day 3 training availability — 2026-10-29 America/Toronto

The core Mac venv has no installed `torch` or `transformers`; those remain in the optional `training` extra. The private stored Day 2 run has zero train records and only two failed validation attempts. The Colab notebook and trainer are runnable code paths, but no GPU session, pretrained checkpoint download, training run, or portable trained artifact has been executed. A pinned DistilBERT source revision and complete real train/validation labels are required before training.

## Strands Decider comparison requirements

The official [Strands Decider inference guide](https://github.com/strands-labs/strands-decider/blob/main/docs/inference.md), checked 2026-10-29, documents a local `strands-decider serve CHECKPOINT --device mps --port 8099` typed `POST /v1/systemone` endpoint. It is a decision model, not a chat completion server. The adapter requires a loopback URL, explicit served model name, checkpoint identity, and device; the server should be launched with its strict-window option for comparisons. The current reference 2B checkpoint also downloads a roughly 4.5 GB base model. With this Mac's 18 GB memory and previously observed 18 GiB free disk, no checkpoint download, server start, memory measurement, or real inference was attempted. The typed HTTP path is fixture-tested only.

## Day 3 Mac check — 2026-10-29 America/Toronto

`jev doctor` still returned `ConnectError` for `qwen2.5:1.5b` and `qwen2.5:7b`; frontier was unconfigured. `ollama` and `uv` were absent from PATH. The available fixed/random decision benchmark ran on macOS 26.5.2 arm64 with no model loaded; run ID and latency results are in `EXPERIMENTS.md`. Process `ru_maxrss` was 31,424,512 bytes before and after that benchmark, a process high-water mark rather than per-policy allocation. Colab, Jev, Strands, and DistilBERT model paths were not measured.

## Day 4 embedding preflight — 2026-10-30 America/Toronto

The core Mac venv has no `torch`, `transformers`, `sentence_transformers`, or `faiss` import. No model weight download or real embedding inference was attempted. The optional adapter requires an immutable revision of [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), whose model card states Apache-2.0 and 384 dimensions; it defaults to local-files-only CPU loading and checks the loaded model's sequence length and normalized output. The [Sentence Transformers API](https://www.sbert.net/docs/package_reference/sentence_transformer/model.html) documents revision pinning, local-files-only loading, and normalized encoding. Sources checked 2026-10-30. Fixture tests do not establish Mac package or model compatibility.

## Day 4 FAISS preflight — 2026-10-30 America/Toronto

`faiss` and NumPy are absent from the core Mac venv, so no native ARM import, save/reload, or search timing is claimed. The optional index uses `IndexFlatIP` over unit-normalized float32 vectors, making its inner-product score cosine similarity under the [official FAISS metric guidance](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances). The [FAISS I/O guide](https://github.com/facebookresearch/faiss/wiki/Index-IO%2C-cloning-and-hyper-parameter-tuning) documents `write_index`/`read_index`. A fake index tests this repository's version-pointer, checksum, and metadata mapping code only. A process-lifetime file lock prevents a second writer; deployment must not assume shared mutable cache state across replicas. Sources checked 2026-10-30.

## Day 4 final Mac check — 2026-10-30 America/Toronto

The project venv ran 99 offline tests successfully. `jev doctor` again reported `ConnectError` for both Ollama tiers and `frontier.configured=false`; evidence is in `evidence/day4/`. The new HTTP integration tests used `httpx.MockTransport` and controlled Jev/cache fixtures, not provider requests. The cache's optional native dependencies and pinned model weights remain absent, so the runtime cache initialization and physical index behavior need a separate Mac validation run after installation.

## Day 5 Mac deployment check — 2026-10-31 America/Toronto

Observed `arm64`; the earlier hardware inventory identifies an M3 Pro with 18 GB unified memory. Docker Engine 29.6.2 was reachable with 8,321,372,160 bytes assigned to the daemon. Disk available fell from about 13 GiB at initial check to 5.8 GiB during kind testing; after the named cluster and its unused node image were removed, it was 8.3 GiB. Existing unrelated Docker containers and images were left intact. The project Compose containers were stopped with their two monitoring volumes retained.

The locked `python:3.12.7-slim-bookworm` ARM gateway image built and passed its actual `/healthz` container check. Compose used Prometheus v3.9.0 and Grafana 12.2.0 on loopback ports. `promtool` accepted the scrape configuration and four recording rules; the gateway target was up, and Grafana provisioned its dashboard. The kind v0.33.0 ARM CLI was downloaded to temporary storage and matched its official SHA-256. Its pinned Kubernetes v1.37.0 node image ran a project-only cluster with two ready gateway pods. The cluster and node image were removed after evidence collection.

Both the container and a pod resolved `host.docker.internal` for the Mac, but a request to native Ollama failed with `Network is unreachable`; in-pod `jev doctor` returned `ConnectError` for both local tiers and frontier unconfigured. The native `ollama` command and trained DistilBERT artifact remain absent. Locust 2.47.0 was installed into a temporary Python 3.14.5 venv and ran a two-request failure-path check; it has not run a real model workload. No Colab GPU, paid provider, MiniLM, native FAISS, or real model residency was available.

## Day 6 Mac and package check — 2026-11-01 America/Toronto

The execution host has Python 3.14.5 on Mac arm64; `docker` is available, while `nvidia-smi`, `nsys`, `ollama`, and `uv` were unavailable in PATH. The data volume had about 75 GiB free at the opening check, an improvement from Day 5; this is not a GPU or model-memory result. The relevant paid API/model environment keys were unset. No Colab runtime was accessible from this session.

The existing `.venv` has test dependencies but no `pip` or `ruff`; system Python has `pip` but initially lacked `hatchling`. Installing `hatchling==1.27.0` into `/tmp/jev-day6-build` required network access beyond the default sandbox. The standard wheel then built successfully and installed with runtime dependencies in `/tmp/jev-day6-fresh`; its CLI imported and `doctor` returned unavailable small/medium tiers plus unconfigured frontier. A separate clean local clone and fresh venv installed the test extra, ran 127 passing tests, and returned HTTP 200 from a temporary loopback `/healthz`. The first loopback bind inside the default sandbox failed with `operation not permitted`; the same bounded local check succeeded with the permitted bind. Neither check ran inference. The final source revision has a later environment-recording test; see the final `EXPERIMENTS.md` entry for its suite count.

## 2026-11-13 Mac update

Native Ollama 0.40.16 is installed at `/usr/local/bin/ollama` with `qwen2.5:1.5b` (986 MB download) and `qwen2.5:7b` (4.7 GB). Both run 100% on the GPU through the llama.cpp runner with a 4,096-token context. With default Ollama settings only one of the two stayed resident after sequential requests. Disk had 67 GiB free before the pulls. The Docker daemon was not running at this check. Evidence: `evidence/day7/mac-live-smoke-20261113.json`.


## 2026-11-16 local test environment

The existing project `.venv` uses Python 3.14.5 and pytest 9.1.1 and successfully ran the full offline suite. The `uv` executable is not on this Mac's PATH, so `make setup-test` was not run here; the current venv already contains the locked core/test runtime needed for `make verify`. A fresh checkout should install uv, then run `make setup-test`. Docker Compose configuration validation passed without starting containers. This check did not contact Ollama, Jev, frontier providers, Colab, or any model service.

## Local inference and evaluation update — 2026-11-19 America/Toronto

The ignored local `runs/` directory contains v2 real-answer observations dated 2026-11-13/14: a 500-prompt small-tier validation set, 578 small-tier train math checkpoints, and 30-prompt pilots for small, medium, and small with strict code output. Sanitized run IDs, model tags, fingerprints, and outcome counts are recorded in `evidence/day7/local-v2-coverage-audit-20261114.json`. These results are separate from the older Day 6 freeze audit and do not establish complete three-tier coverage or a final frozen comparison. The model tag is captured, but the output records do not include an immutable weight digest.

On 2026-11-19, an authorized `jev doctor` check returned `ConnectError` for both configured Ollama URLs; the sanitized output is `evidence/day7/mac-doctor-20261119.json`. A bounded 10-prompt CLI invocation reused existing checkpoint rows and did not issue generation requests. Frontier was unconfigured. This session made no paid calls and did not start Docker, Colab, model downloads, or other compute.

The runner's resumed-work summary is locally verified with Python 3.14.5 and the existing test environment. It reports checkpoint reuse, current backend attempts, and current responses separately. No dependency or model download was needed.

After checkpoint summary reporting, `make verify` passed **150 tests** with one existing Starlette deprecation warning. After task-filter support, it passed **152 tests**; after exact prompt-ID selection, it passed **153 tests** with the same warning. Latest raw output: `evidence/testing/offline-after-prompt-id-filter-20261119T2246-0500.txt`.

The 2026-11-19 `docker info` check found no Docker Desktop daemon socket. Containerized code evaluation and local kind/Compose execution therefore cannot run in this session; no container or cluster was started. Sanitized output: `evidence/day7/mac-docker-20261119.json`.

Later on 2026-11-19, the installed Ollama 0.40.16 server was started on `127.0.0.1:11434` only. `/api/tags` reported `qwen2.5:1.5b` digest `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b` and `qwen2.5:7b` digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`. The gateway doctor found both configured models installed. A bounded small-tier train smoke made one new request and reused 578 saved checkpoints. Sanitized run details: `evidence/day7/mac-local-eval-smoke-20261119.json`.

The evaluation command has task-level filtering for collecting non-code results while Docker-based code scoring is offline, and exact prompt-ID filtering for a bounded retry. Both are applied locally and do not require an additional package or service.

Docker Desktop 29.6.2 was later started from the installed app bundle. It reported an ARM64 daemon with an 8,321,372,160-byte memory limit. The cached `python:3.12.7-slim-bookworm` image was ARM64 with image ID `sha256:60d9996b6a8a3689d36db740b49f4327be3be09a21122bd02fb8895abb38b50d`. Small-tier code scoring used ephemeral network-disabled containers; no evaluation containers remained after the run. The final Mac training coverage and exception counts are in `evidence/day7/small-train-full-audit-20261119.json`.

At 2026-11-19T23:24:45-05:00, the medium-tier evaluation command was active in the Codex-managed shell session, while native Ollama served `qwen2.5:7b` at `127.0.0.1:11434`. `ollama ps` showed the 4.8 GB model on GPU with a 4,096-token context; `memory_pressure` reported 28% system memory free. Docker Desktop was stopped during this non-code workload. While active, the process was visible in the command runner session and its prompt checkpoints were written under the ignored `runs/day2-checkpoints/`; it did not appear as a separate app window. See `evidence/day7/medium-train-runtime-snapshot-20261119T2324-0500.json` for the sanitized snapshot. These are point-in-time readings, not a memory trace or a completed model comparison.

At 23:38, the evaluation command exited 130 after the requested overnight pause, then the loopback Ollama server was stopped too. A final inventory confirmed 420 intact checkpoint files and 62% system memory free. Tomorrow's resume command starts Ollama explicitly on loopback and reuses those checkpoint files; see `evidence/day7/medium-train-stop-audit-20261119.json`.

On 2026-11-20, Ollama 0.40.16 was restarted with `OLLAMA_HOST=127.0.0.1:11434`. It loaded `qwen2.5:7b` at digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e` on Apple Metal; `ollama ps` reported 4.8 GB, 4,096-token context, and 100% GPU. The resumed evaluation finished with 1,260 train math/choice rows, reusing 420 checkpoint records. At 11:10 local time, system memory free was 27%. Docker Desktop UI processes were present but `docker info` could not connect to its daemon socket; no Docker task was started for this non-code phase.

The medium validation math/choice run later completed 420 unique prompts under Ollama with no Docker dependency. At session close (11:51 local time), the evaluation process and Ollama server were stopped and system memory free was 76%. The Docker Desktop UI process remained, but its daemon was still unreachable; the attempted CLI restart timed out trying to stop stale helpers. No containers or clusters were started. See `evidence/day8/mac-docker-blocker-20261120.json` for the sanitized final state.

On the later resume, the stale Docker Desktop UI/helper processes were terminated and `docker desktop start --detach` restored the daemon. It reported engine 29.6.2, aarch64, with 8,321,372,160 bytes assigned. The cached ARM sandbox image had ID `sha256:60d9996b6a8a3689d36db740b49f4327be3be09a21122bd02fb8895abb38b50d`. Medium train code completed through the configured isolated evaluator; `docker ps` showed no containers afterward. Ollama was restarted loopback-only for that run. At 17:40 local time, the model had unloaded after its keep-alive and system memory free was 72%; no validation code request had started yet.

By 17:54 local time, medium validation code had completed its initial 80-prompt run plus two bounded exact-ID recovery attempts for `mbpp:401`. All other rows completed scoring; the three attempts for that ID remained `blocked/environment_error`. A trivial call through the same sandbox function passed, but the prompt-specific error is undiagnosed. No evaluation process or Docker container remained active. The loopback Ollama server process was still up with no model resident, and system memory free was 68%.

At 18:07 local time, the restricted command runner could not access Docker's API socket; the Docker CLI reported permission denied. The local network-disabled scorer was run with the authorized elevated execution path against the saved validation response and emitted a Python `SyntaxError`, confirming the generated code was invalid rather than blocked by Docker. Docker Engine reported 29.6.2/aarch64 with 8,321,372,160 bytes assigned during that diagnostic. No model request was made, no paid API was called, and the ephemeral container exited. The response was reclassified as incorrect after the sandbox fix; see the rescore diagnostic and audit in `evidence/day8/`.

Later on 2026-11-20, native Ollama 0.40.16 served the installed `qwen2.5:1.5b` model for bounded prompted-router decisions. Both model tags were installed and the pre-run `memory_pressure` reading showed 75% free. The 500-decision validation batch was serial with 24 output tokens per request; follow-up train pilots were capped at 9 and 30 decisions. Local runs used no paid provider and made no generator-backend calls. The shell network sandbox denied direct loopback access, so the authorized local execution path was used. Command summaries and aggregate usage are in `evidence/day8/prompted-small-*.txt` and `prompted-small-audit-20261120.json`.

The existing Python 3.14.5 `.venv` ran `make verify` after the D4/D5 work: compileall succeeded and **162 tests passed**. One Starlette/httpx deprecation warning remains. No networked provider or model service is part of this offline suite; raw output is `evidence/testing/offline-suite-day8-20261120.txt`.

After prompted-router v4, `make verify` again completed compileall and **162 offline tests passed** in 0.77 seconds. The only warning remains the existing Starlette `TestClient`/httpx deprecation; no networked model/provider was contacted. Full output: `evidence/testing/offline-suite-day8-post-v4-20261120.txt`.

On 2026-11-20, the local Ollama prompted-small v4 router ran a 30-decision train pilot followed by 500 validation decisions. Each request was capped at 24 output tokens; no answer-generation or paid-provider request was made. The first validation invocation ran in the restricted shell and recorded 500 loopback `ConnectError`s. An elevated local inference invocation then hit an already-existing output path after inference completed, so it has no durable decisions. The captured retry used `runs/day8-prompted-small-validation-v4-rerun-20261120.jsonl` and selected on 500/500 rows. Both failure records remain in ignored `runs/` for provenance. See the v4 hash-backed audit for input hashes and usage totals.

On 2026-11-21, `tests/routing/test_evaluate.py` passed all four focused tests after the output-path reservation fix. The existing-path regression uses a patched router call counter and a preserved sentinel file; no model or provider was contacted. Output: `evidence/testing/evaluate-output-collision-20261121.txt`.

Also on 2026-11-21, the v4 audit helper's focused tests passed (2 tests) without model/provider access. Output: `evidence/testing/prompted-router-audit-focused-20261121.txt`.

On 2026-11-21, the full `make verify` after the evaluator output reservation and prompted-audit tests passed compileall plus 165 offline tests in 0.82 seconds. The only warning is the existing Starlette/httpx deprecation. No networked model or provider was used. Output: `evidence/testing/offline-suite-day9-20261121.txt`.

On 2026-11-21, the Day 6 Colab notebook structural tests passed (2 tests) on the Mac Python 3.14 venv. They do not establish Colab/GPU/vLLM compatibility; no runtime was provisioned. Evidence: `evidence/testing/day6-colab-notebook-focused-20261121.txt`.

The 2026-11-21 full verification after notebook and freeze-handoff changes passed compileall plus 167 offline tests in 1.20 seconds. The only warning remains the Starlette/httpx deprecation; no external service was contacted. Output: `evidence/testing/offline-suite-day9-post-notebook-20261121.txt`.

A read-only local runtime preflight on 2026-11-21 found Docker Engine 29.6.2 (aarch64; 8,321,372,160 bytes assigned), installed `qwen2.5:7b` and `qwen2.5:1.5b` Ollama models, no running containers, and no loaded Ollama model. System memory free was 40%, and the root volume had 79 GiB available. Default shell checks could not reach the local Docker socket or Ollama loopback; authorized read-only checks succeeded. No service/model state was changed and no inference ran. Full observations: `evidence/day9/local-runtime-preflight-20261121.txt`.

A one-request local integration smoke on 2026-11-21 ran the gateway bound to `127.0.0.1:8080`; `jev smoke --tier small` returned HTTP 200 through `qwen2.5:1.5b` with `Hello!` and a 16-token generation cap. Ollama briefly loaded the model at 1.2 GB/100% GPU, then it was explicitly unloaded. The gateway exited, `ollama ps` was empty, and Docker had no running containers. This is connectivity evidence only, not a quality/latency claim. Full output and cleanup: `evidence/day9/small-gateway-smoke-20261121.txt`.

The Day 6 notebook cleanup change was checked offline on 2026-11-21: 2 static tests passed, including Python compilation for every notebook cell and cleanup-path assertions. No Colab runtime or GPU was used. Evidence: `evidence/testing/day6-colab-notebook-cleanup-20261121.txt`.

The 2026-11-21 full suite after the bounded local smoke and notebook cleanup change passed compileall plus 167 offline tests in 0.85 seconds. One existing Starlette/httpx deprecation warning remains. No external model/provider was contacted by the suite. Output: `evidence/testing/offline-suite-day9-post-cleanup-20261121.txt`.

The 2026-11-21 release audit reconciliation verified `LICENSE` is tracked and MIT is declared by package metadata and contributor guidance. The old 85-member wheel predates current changes. This environment has no `uv`, no `.venv` pip module, and no system `build`/`hatchling`; the current revision wheel has not been built. Reconciled findings: `evidence/day9/release-audit-reconciliation-20261121.txt`.

The current-revision `make build` attempt on 2026-11-21 failed before building because `uv` is missing from PATH (exit status 2). The active venv has no pip module or hatchling; system Python has neither build nor hatchling. No network install was attempted and no wheel was generated. Raw output and retry condition: `evidence/day9/package-build-blocker-20261121.txt`.

The 2026-11-21 progress-figure generator uses a separate `.venv-figures` (ignored) created with system Python 3.14.5 and `requirements/figures.txt` (matplotlib 3.11.2, numpy 2.5.5, installed from PyPI with pip). The core `.venv`, `pyproject.toml`, and `uv.lock` are unchanged, so the gateway and offline suite remain plot-free. `make verify` then passed compileall plus 174 offline tests (167 existing + 7 figure-loader tests), one existing Starlette/httpx deprecation warning. Output: `evidence/testing/offline-suite-day9-figures-20261121.txt`.

On 2026-11-22, built the current revision (`c3eb8c80f7178d01b858eef53363836cdf2e4617`) with `uv 0.13.9` and `hatchling 1.33.0` in an isolated temporary tools venv; the wheel and sdist were written under `/private/tmp`, not into the repository. The wheel installed with the test extra into a fresh non-CUDA Python 3.14 venv. CLI help and imports succeeded, `pip check` found no broken requirements, and the full suite passed 174 tests with one existing deprecation warning. The core wheel has no Torch/CUDA members or dependencies. The default PATH still lacks `uv`, so `make build` has not been rerun as a Make target. Exact artifact hashes and commands: `evidence/day10/package-build-install-20261122.txt`.

On 2026-11-22, reviewed Laya 0.5.2's upstream repository, published license, local service protocol, checkpoint revision controls, PyPI provenance, documented task-performance limits, and a historical security issue. The gateway now defaults to the Laya wire-compatible endpoint only on loopback and sends no API key. Laya remains uninstalled; no checkpoint was downloaded and no inference was run. Findings and limits: `evidence/day10/laya-source-review-20261122.txt`; setup instructions: `docs/LAYA_SETUP.md`.


On 2026-11-22, the optional CPU Compose overlay was built and run on Docker Desktop for Apple Silicon. Laya used `torch==2.14.0+cpu` from the official PyTorch CPU wheel index to avoid pulling a CUDA build on Linux ARM; Laya's reviewed model checkpoint downloaded to a named Docker volume. Both services passed their health checks, and gateway-container DNS reached Laya at `http://laya:8000/health` with HTTP 200. A single bounded auto-routing request through the loopback gateway selected `qwen2.5:7b` and returned `Hello!`. Compose services were stopped; the checkpoint volume remains available for next startup. This is connectivity evidence only. After the Compose/config edits, `make verify` passed compileall and 181 tests (one existing Starlette/httpx deprecation warning); both Compose configs and `git diff --check` passed. Evidence: `evidence/testing/laya-compose-smoke-20261122.txt` and `evidence/testing/laya-compose-suite-20261122.txt`.


## Virtual GPU DistilBERT notebook — 2026-11-24 America/Toronto

Prepared `notebooks/day3_distilbert.ipynb` for a user-started Colab or compatible CUDA runtime. It verifies a committed source archive by SHA-256, checks GPU availability, installs training dependencies without requesting a Torch replacement, verifies the Torch build stays unchanged, accepts only private train/validation label files, enforces all three recorded-cost tiers and split separation, pins the base-model repository revision, invokes the existing trainer, checks artifact metadata/reload evidence, and downloads a run-specific artifact archive. The notebook was not executed on a GPU; no checkpoint was downloaded, and no training or evaluation run occurred.

The notebook remains gated on real, comparable three-tier labels. The latest audit still reports zero labeled train and validation rows, with frontier outcomes absent and local recorded charges unknown. Prepare nonempty label files locally only after those prerequisites are met.

## Colab profile for everyday grading and retraining — 2026-12-02 America/Toronto

`notebooks/everyday_colab.ipynb` defines a separate Colab profile:
- **Ollama:** pinned to the Mac's 0.40.16, listening on loopback only.
- **Model files:** stored on the runtime's local disk.
- **Judge:** `phi4:14b`, which must match the Mac's digest.
- **Concurrent grading:** 2, 4 or 6 requests, chosen from GPU memory.
- **Results:** finished grades and training outputs are kept on the user's Google Drive.
- **Training packages:** Colab's preinstalled PyTorch and Transformers are used as-is. Their versions are recorded rather than pinned.

The run writes its actual GPU, driver, CUDA, Python, package versions and timings to `evidence/everyday-colab-environment-<run>.json`. As of this entry the notebook has not been run; no Colab GPU has been allocated, and Mac and Colab results are not yet mixed anywhere.

### Colab run — 2026-12-02/03

The everyday Colab profile ran once on the following stack:
- Tesla T4, 15,360 MiB, driver 580.82.07, CUDA 13.0
- Python 3.13.16, torch 2.14.1+cu130, Transformers 5.23.0
- Ollama 0.40.16 with `OLLAMA_NUM_PARALLEL=2`

The judge digest matched the Mac's. Grading took 1.9 h and training 33 min. The model was trained under Transformers 5.23.0 and loaded on the Mac for export and evaluation under the CLI environment's Transformers. Record: `evidence/everyday-colab-environment-20261130.json`.

## Local SearXNG for web access — 2026-12-03 America/Toronto

`deploy/searxng/compose.yaml` runs `searxng/searxng:2026.12.3-44427d4a8@sha256:86536739a79dcc0dfd2d5be129b241333ed0a3134cf393959957ab4f3b3c065d` (arm64, about 100 MB image) on Docker 29.6.2 and Compose 5.3.1.
- **Network:** bound to `127.0.0.1:8888` only.
- **Limits:** `mem_limit` 384m, 1 CPU, 2 Granian blocking threads, no restart policy, `no-new-privileges`.
- **Secret:** `SEARXNG_SECRET` lives in the git-ignored `deploy/searxng/searxng.env` (mode 600), created by `scripts/searxng_secret.sh`.
- **Engines:** general search uses DuckDuckGo (default), plus Brave and Bing enabled in `settings.yml`, and the image's Google CSE.
- **Measured:** 124–146 MiB resident and 0.6–0.9% CPU while idle.

## Colab T4 vLLM run — 2026-12-05 UTC

`vllm-t4-20261205T041550Z` ran on a free Colab Tesla T4, 15,360 MiB, compute capability 7.5, driver 580.82.07, with Python 3.13.16.
- **Installed:** `pip install vllm==0.33.0` brought torch 2.14.0+cu130 (CUDA 13.0) and Transformers 5.20.2. Pip reported conflicts only with Colab-preinstalled packages that the run does not use (cudf-cu13, google-adk).
- **Kernels:** FlashAttention 2 needs compute capability 8.0 or higher, so attention used vLLM's Triton backend. The FlashInfer top-p/top-k sampler fell back for the same reason.
- **Hugging Face:** downloads were unauthenticated (no HF token).

These results stay separate from the Mac profiles. Record: `evidence/colab/vllm-t4-20261205T041550Z/summary.json`.
