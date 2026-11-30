# Training Laya's open example-learning heads (vega fit)

This is the open-source, no-cost way to adapt Laya to this project's routing task. A frozen Qwen3.5-0.8B reader turns each prompt into features. A small head per success question (PCA plus L2-regularized logistic regression, vegaml's `TTTHead`) learns from saved train outcomes. Nothing is generated, no paid service is used, and the held-out test split is never read.

All components are Apache-2.0 and ungated: laya 0.5.7, vegaml 0.20.2, `nandakishorm/vega-U` @ `3243ade3`, and `Qwen/Qwen3.5-0.8B` @ `2fc06364`. vegaml's separately licensed commercial "continuous learning" is **not** used. The environment is isolated from the project lock because it needs Transformers 5.x and Laya 0.5.7, while the CLI pins Laya 0.5.2.

## One-time setup

```bash
make setup-laya-vega    # .venv-laya-vega from the exact hashed lock (Apple Silicon, macOS 14+)
make fetch-laya-vega    # ~1.8 GB, resumable, SHA-256/git-hash verified; safe to re-run
```

`fetch-laya-vega` exists because Hugging Face's Xet CDN returned HTTP 403 on this network, and `huggingface_hub` discarded partial files when connections reset. It writes the standard cache layout, so all runs can use `HF_HUB_OFFLINE=1`.

## Each training round

Keep the Mac **plugged in and awake**. On 2026-11-30, system sleep turned about 25 minutes of compute into 4 hours of wall time and reset downloads. The targets below wrap long steps in `caffeinate -i`.

```bash
make laya-vega-features RUN=20261130   # frozen-reader features for train+validation, ~8-10 min
make laya-vega-sweep    RUN=20261130 SWEEP_REPORT=evidence/day13/laya-vega-sweep-20261130.json   # seconds
make laya-vega-audit PREDICTIONS=runs/laya-vega-tuned-validation-20261130.jsonl \
                     AUDIT=evidence/day13/laya-vega-tuned-audit-20261130.json
```

- **Features** (`scripts/laya_vega_features.py`) are computed once per reader and question wording. They are cached privately under `runs/` and printed with progress lines. Change the question text and you need new features.
- **Sweep** (`scripts/laya_vega_head_sweep.py`) chooses the PCA size and L2 strength per question by group-aware 5-fold out-of-fold log loss on **train only**. It fits one temperature on those out-of-fold predictions, refits on all train rows, and scores validation once. vegaml's default head (k=128, l2=0.01) is scored the same way as a reference.
- **Audit** (`scripts/laya_success_probe_audit.py`) reports calibration, AUC with group bootstrap, tier ordering, and the same-share routing sweep against the saved validation outcomes.

The original end-to-end path (`scripts/laya_vega_fit_experiment.py`, about 25 minutes awake) is kept for reproducing run `laya-vega-fit-20261130`. It uses `laya.Agent.fit` directly, which fits on 75% of train and calibrates on the remaining 25%.

## Rules

- Select head settings, temperatures, and any future threshold on train or validation only, as stated in each report. Never use the test split until the policy is frozen.
- Labels are "the saved answer scored correct". Parse errors count as not correct, and backend or evaluator errors are excluded.
- Do not add benchmark metadata, such as the task type, to the input state. The CLI does not have it at decision time.
- Record each run's ID, versions, model revisions, hashes, and timings in `docs/STATUS.md` and `docs/EXPERIMENTS.md`. Raw predictions, features, and fitted heads stay in ignored `runs/`.

## Measured so far

| Run | Head | Validation AUC small / medium | Notes |
|---|---|---|---|
| `laya-vega-fit-20261130` | zero-shot engine | 0.493 / 0.502 | no signal |
| `laya-vega-fit-20261130` | `Agent.fit` default (k=128, l2=0.01) | 0.694 / 0.763 | 75% of train; small head needed temperature 20 |
| `laya-vega-sweep-20261130` | reference k=128, l2=0.01, all train, OOF temperature | **0.754 / 0.779** | Brier beats base rate for both (0.188/0.228, 0.128/0.158); routing +10.4 at 30% small |
| `laya-vega-sweep-20261130` | train-selected k=16, l2=0.01 | 0.695 / 0.778 | best calibrated (ECE 0.036/0.024), but within-task AUC drops (math 0.53, code 0.58) and routing lift falls to +4 |

| `laya-vega-sweep-aurc-20261130` | pre-registered OOF-AURC selection (small k=32/l2=0.1, medium k=64/l2=0.01) | 0.723 / 0.786 (risk–coverage AURC 0.207 / 0.079) | ties DistilBERT (AUC 0.721 / 0.808, AURC 0.233 / 0.076) on keep-on-medium; see `evidence/day13/router-risk-coverage-20261130.json` |

Lesson: out-of-fold log loss favors heads that mostly separate task types. For routing, select on out-of-fold *within-task* AUC or the routing sweep instead. That rule was formed after seeing validation, so confirm it on a fresh split or the frozen test.

Serving cost is one frozen-reader pass per question: about 0.1–0.25 s on an M3 Pro with MPS, and roughly 3.2 GB of process memory.
