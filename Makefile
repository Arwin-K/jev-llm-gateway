UV ?= uv
PYTHON ?= .venv/bin/python

.PHONY: setup-test verify test compile build setup-figures figures \
	laya-config setup-laya doctor-local chat route ui export-router \
	setup-laya-vega fetch-laya-vega laya-vega-features laya-vega-sweep laya-vega-audit \
	setup-distilbert fetch-distilbert distilbert-success \
	fetch-everyday everyday-manifest everyday-answers everyday-label distilbert-everyday export-everyday-router \
	everyday-colab-bundle everyday-colab-import everyday-router-eval \
	web-setup web-up web-down

# Install the locked, offline test environment without optional model stacks.
setup-test:
	$(UV) sync --locked --extra test --extra ui

# Full local regression path: syntax checks followed by the offline suite.
verify: compile test

test:
	$(PYTHON) -m pytest -q

compile:
	$(PYTHON) -m compileall -q src load scripts tests

build:
	$(UV) build

# Optional: regenerate docs/figures/progress from committed evidence (separate venv).
FIGURES_PYTHON ?= .venv-figures/bin/python

setup-figures:
	python3 -m venv .venv-figures
	$(FIGURES_PYTHON) -m pip install -r requirements/figures.txt

figures:
	$(FIGURES_PYTHON) scripts/make_progress_figures.py

# Create a private, shell-compatible native Laya profile without overwriting user config.
laya-config:
	@if [ -e .env.laya ]; then \
		echo ".env.laya already exists; leaving it unchanged"; \
	else \
		cp config/laya.env.example .env.laya && echo "Created .env.laya from config/laya.env.example"; \
	fi

# Install the CLI and native Laya runtime from the committed lockfile.
setup-laya:
	UV_PROJECT_ENVIRONMENT=.venv-laya $(UV) sync --locked --extra test --extra laya --extra ui

doctor-local:
	@test -f .env.laya || { echo "Run 'make laya-config' and review .env.laya first"; exit 2; }
	@set -a; . ./.env.laya; set +a; .venv-laya/bin/laya-gateway doctor

chat:
	@test -f .env.laya || { echo "Run 'make laya-config' and review .env.laya first"; exit 2; }
	@test -n "$(PROMPT)" || { echo "Usage: make chat PROMPT='your question' [MODEL=auto|small|medium|frontier]"; exit 2; }
	@set -a; . ./.env.laya; set +a; HF_HUB_OFFLINE=1 .venv-laya/bin/laya-gateway chat --show-route --model '$(if $(MODEL),$(MODEL),auto)' $(if $(filter 1 yes true,$(WEB)),--web,) '$(PROMPT)'

# Interactive terminal chat: every message is routed; /help lists commands.
# Textual draws on stderr, so it must not be redirected.
ui:
	@test -f .env.laya || { echo "Run 'make laya-config' and review .env.laya first"; exit 2; }
	@set -a; . ./.env.laya; set +a; HF_HUB_OFFLINE=1 .venv-laya/bin/laya-gateway ui

# Show where auto routing would send a prompt and why, without generating an answer.
route:
	@test -f .env.laya || { echo "Run 'make laya-config' and review .env.laya first"; exit 2; }
	@test -n "$(PROMPT)" || { echo "Usage: make route PROMPT='your question'"; exit 2; }
	@set -a; . ./.env.laya; set +a; HF_HUB_OFFLINE=1 .venv-laya/bin/laya-gateway route '$(PROMPT)'

# ---------------------------------------------------------------------------
# Laya example-learning (vega fit) experiments: isolated venv, offline models, train-only selection.
# See docs/LAYA_VEGA_TRAINING.md. Keep the Mac awake and plugged in; caffeinate holds idle sleep.
VEGA_PYTHON ?= .venv-laya-vega/bin/python
RUN ?= $(shell date +%Y%m%d)
TRAIN_RESULTS ?= runs/day2-run-9c5c3a051c9640b98305c10ca00fa475.jsonl runs/day2-run-c20ce8a09e874424ad8fb67132d5ce48.jsonl \
	runs/day2-run-263a6f59ec7d493cbdf0dd205cbaaf21.jsonl runs/day2-run-9593d68d79c5455b980a2cf83fbe818b.jsonl
VALIDATION_RESULTS ?= runs/day2-run-ddd52bb7b6c74b15b68a1df581e8ba1b.jsonl \
	runs/day2-run-1024c23932c74897a9c95604c7f88836.jsonl runs/day2-run-66afe463970d4f04900c50c204c1510f.jsonl
FEATURES ?= runs/laya-vega-features-$(RUN).npz
SWEEP_REPORT ?= evidence/laya-vega-sweep-$(RUN).json

# Exact hashed environment that produced the 2026-11-30 results (Apple Silicon, macOS 14+).
setup-laya-vega:
	$(UV) venv .venv-laya-vega --python 3.14
	$(UV) pip install --python $(VEGA_PYTHON) --require-hashes -r requirements/laya-vega.txt

# Resumable, hash-verified model download (~1.8 GB, Apache-2.0); safe to re-run.
fetch-laya-vega:
	bash scripts/fetch_laya_vega_models.sh

# One frozen-reader pass over train + validation (~10 min awake on an M3 Pro).
laya-vega-features:
	HF_HUB_OFFLINE=1 caffeinate -i $(VEGA_PYTHON) scripts/laya_vega_features.py --output $(FEATURES)

# Seconds: select head settings on train folds only, then score validation once.
laya-vega-sweep:
	$(VEGA_PYTHON) scripts/laya_vega_head_sweep.py --features $(FEATURES) --train-results $(TRAIN_RESULTS) \
		--tuned-output runs/laya-vega-tuned-validation-$(RUN).jsonl \
		--reference-output runs/laya-vega-reference-validation-$(RUN).jsonl \
		--oof-output runs/laya-vega-tuned-oof-train-$(RUN).jsonl \
		--report $(SWEEP_REPORT) --run-id laya-vega-sweep-$(RUN)

# Audit one validation prediction file: make laya-vega-audit PREDICTIONS=runs/... AUDIT=evidence/...json
laya-vega-audit:
	@test -n "$(PREDICTIONS)" -a -n "$(AUDIT)" || { echo "Usage: make laya-vega-audit PREDICTIONS=<runs file> AUDIT=<evidence json>"; exit 2; }
	$(PYTHON) scripts/laya_success_probe_audit.py --run-id $(notdir $(basename $(AUDIT))) \
		--probe-name laya-vega-fit-probe --question-version laya-vega-success-v1 \
		--validation-probe $(PREDICTIONS) --validation-results $(VALIDATION_RESULTS) --output $(AUDIT)

# ---------------------------------------------------------------------------
# DistilBERT success classifier (open, Apache-2.0 base): same labels, folds and selection rule.
DISTILBERT_PYTHON ?= .venv-distilbert/bin/python
MANIFESTS ?= runs/day2-manifest.jsonl
DISTILBERT_REPORT ?= evidence/distilbert-success-sweep-$(RUN).json

setup-distilbert:
	UV_PROJECT_ENVIRONMENT=.venv-distilbert $(UV) sync --locked --extra test --extra training

fetch-distilbert:
	bash scripts/fetch_distilbert_model.sh

# ~45 min awake on an M3 Pro (MPS): 2 learning rates x 5 folds x up to 4 epochs, then the final fit.
distilbert-success:
	HF_HUB_OFFLINE=1 caffeinate -i $(DISTILBERT_PYTHON) scripts/distilbert_success_sweep.py \
		--manifest $(MANIFESTS) --train-results $(TRAIN_RESULTS) \
		--validation-output runs/distilbert-success-validation-$(RUN).jsonl \
		--oof-output runs/distilbert-success-oof-train-$(RUN).jsonl \
		--model-dir runs/distilbert-success-model-$(RUN) \
		--report $(DISTILBERT_REPORT) --run-id distilbert-success-sweep-$(RUN)

# Package a trained DistilBERT success classifier as a CLI router (thresholds recomputed from train only).
export-router:
	$(PYTHON) scripts/export_success_router.py --model-dir runs/distilbert-success-model-$(RUN) \
		--sweep-report $(DISTILBERT_REPORT) --oof runs/distilbert-success-oof-train-$(RUN).jsonl \
		--train-results $(TRAIN_RESULTS) --output runs/success-router-$(RUN)

# ---------------------------------------------------------------------------
# Everyday-prompt labels (docs/EVERYDAY_ROUTER_DATA.md): open chat-style prompts, answered by both
# local models and graded by a judge from another model family, so the router learns normal traffic.
EVERYDAY_RUN ?= 20261130
EVERYDAY_MANIFEST ?= runs/everyday-manifest-$(EVERYDAY_RUN).jsonl
EVERYDAY_LABELS ?= runs/everyday-labels-$(EVERYDAY_RUN).jsonl
EVERYDAY_JUDGE ?= phi4:14b
# Prompts a model fails on every retry; recorded in the bundle and left out of the labels (docs/DECISIONS.md).
EVERYDAY_UNANSWERED ?= everyday:dolly:6696
LABEL := $(PYTHON) scripts/everyday_label.py

fetch-everyday:
	bash scripts/fetch_everyday_sources.sh

everyday-manifest:
	$(PYTHON) scripts/everyday_dataset.py --output $(EVERYDAY_MANIFEST)

# Answers only, as the CLI serves them (~2.8 h awake on an M3 Pro, resumable). The first half of
# everyday-label, and the Mac half of the Colab split below.
everyday-answers:
	caffeinate -i sh -c '$(LABEL) generate --manifest $(EVERYDAY_MANIFEST) --tier small --model qwen2.5:1.5b \
		--output runs/everyday-answers-small-$(EVERYDAY_RUN).jsonl && \
	$(LABEL) generate --manifest $(EVERYDAY_MANIFEST) --tier medium --model qwen2.5:7b \
		--output runs/everyday-answers-medium-$(EVERYDAY_RUN).jsonl'

# Everything on the Mac: ~8 h awake on an M3 Pro (18 GB), resumable: answers (~2.8 h), then the judge
# grades all ~2,400 answers (~5.4 h; `ollama pull $(EVERYDAY_JUDGE)` first, 9.1 GB).
everyday-label: everyday-answers
	caffeinate -i sh -c '$(LABEL) judge --manifest $(EVERYDAY_MANIFEST) --judge-model $(EVERYDAY_JUDGE) \
		--answers runs/everyday-answers-small-$(EVERYDAY_RUN).jsonl runs/everyday-answers-medium-$(EVERYDAY_RUN).jsonl \
		--output runs/everyday-judgments-$(EVERYDAY_RUN).jsonl && \
	$(LABEL) labels --manifest $(EVERYDAY_MANIFEST) --judgments runs/everyday-judgments-$(EVERYDAY_RUN).jsonl \
		--output $(EVERYDAY_LABELS) --test-output runs/everyday-labels-test-$(EVERYDAY_RUN).jsonl'

# Retrain the router on benchmark + everyday labels with the same pre-registered selection rule.
distilbert-everyday:
	$(MAKE) distilbert-success MANIFESTS="runs/day2-manifest.jsonl $(EVERYDAY_MANIFEST)" \
		TRAIN_RESULTS="$(TRAIN_RESULTS) $(EVERYDAY_LABELS)" RUN=everyday-$(EVERYDAY_RUN)

export-everyday-router:
	$(MAKE) export-router TRAIN_RESULTS="$(TRAIN_RESULTS) $(EVERYDAY_LABELS)" RUN=everyday-$(EVERYDAY_RUN)

# Score validation once, current vs everyday router, per the pre-registered adoption rule (docs/DECISIONS.md).
everyday-router-eval:
	HF_HUB_OFFLINE=1 .venv-laya/bin/python scripts/everyday_router_eval.py \
		--manifests runs/day2-manifest.jsonl $(EVERYDAY_MANIFEST) \
		--validation-results $(VALIDATION_RESULTS) $(EVERYDAY_LABELS) \
		--router current=runs/success-router-20261130 everyday=runs/success-router-everyday-$(EVERYDAY_RUN) \
		--output evidence/everyday-router-eval-$(EVERYDAY_RUN).json

# Colab split (docs/EVERYDAY_ROUTER_DATA.md): answers stay on the Mac; the judge and retraining run in
# notebooks/everyday_colab.ipynb on a GPU. Pack after everyday-answers finishes; import the notebook's zip.
everyday-colab-bundle:
	$(PYTHON) scripts/everyday_colab.py pack --everyday-run $(EVERYDAY_RUN) --judge-model $(EVERYDAY_JUDGE) \
		--allow-unanswered $(EVERYDAY_UNANSWERED) \
		--train-results $(TRAIN_RESULTS) --output runs/everyday-colab-bundle-$(EVERYDAY_RUN).zip

everyday-colab-import:
	@test -n "$(RESULTS)" || { echo "Usage: make everyday-colab-import RESULTS=<downloaded results zip>"; exit 2; }
	$(PYTHON) scripts/everyday_colab.py unpack '$(RESULTS)'

# ---------------------------------------------------------------------------
# Optional web access: a local SearXNG metasearch instance on 127.0.0.1:8888 (docs/ROUTER.md, "Web access").
# Needs Docker Desktop running. Free, no account; searches go from this machine to public search engines.
SEARXNG := docker compose -f deploy/searxng/compose.yaml
SEARXNG_URL ?= http://127.0.0.1:8888

web-setup:
	sh scripts/searxng_secret.sh
	$(SEARXNG) pull

web-up:
	sh scripts/searxng_secret.sh
	$(SEARXNG) up -d
	sh scripts/searxng_wait.sh $(SEARXNG_URL)

web-down:
	$(SEARXNG) down
