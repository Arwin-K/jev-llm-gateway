"""Open, local keep-or-escalate router built from a trained success classifier.

The router scores P(this cheaper tier's answer is correct) for each configured cheaper tier and
walks them cheapest first. It keeps a prompt on the first tier whose probability clears that
tier's threshold, and otherwise escalates to the user's frontier model. The thresholds come from
the artifact, which chose them on train out-of-fold predictions for a kept-accuracy target. When
no frontier model is enabled, the prompt goes to the most capable local tier, and the decision
says it would have escalated. Nothing here calls a paid service; generation happens elsewhere.

Artifact layout (see scripts/export_success_router.py):
    <dir>/router.json   manifest: tiers, backend models, temperatures, thresholds per target
    <dir>/model/        Hugging Face sequence-classification model with one output per tier
"""
from __future__ import annotations

import asyncio
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol

from .contracts import Decision, RoutingError, RoutingRequest

ARTIFACT_KIND = 'keep-or-escalate-success-classifier'
FORMAT_VERSION = 1
EVENT = 'specified generator answer externally scores correct'
LOCAL_ORDER = ('small', 'medium')


class RouterArtifactError(RuntimeError):
    pass


@dataclass(frozen=True)
class RouterManifest:
    path: Path
    tiers: tuple[str, ...]
    backend_models: Mapping[str, str]
    temperatures: Mapping[str, float]
    thresholds: Mapping[str, Mapping[str, float | None]]
    max_length: int
    run_id: str
    raw: Mapping

    def thresholds_for(self, target: str) -> Mapping[str, float | None]:
        if target not in self.thresholds:
            raise RouterArtifactError(f'router has no thresholds for target {target}; '
                                      f'available: {", ".join(sorted(self.thresholds))}')
        return self.thresholds[target]


def load_manifest(path: Path) -> RouterManifest:
    try:
        raw = json.loads((path / 'router.json').read_text())
    except (OSError, ValueError) as exc:
        raise RouterArtifactError(f'router manifest missing or invalid in {path}') from exc
    if raw.get('artifact_kind') != ARTIFACT_KIND or raw.get('format_version') != FORMAT_VERSION:
        raise RouterArtifactError('not a keep-or-escalate success router artifact of a supported version')
    tiers = tuple(raw.get('tiers') or ())
    if not tiers or any(t not in LOCAL_ORDER for t in tiers) or len(set(tiers)) != len(tiers):
        raise RouterArtifactError('router tiers must be distinct cheaper tiers (small, medium)')
    temps, thresholds = raw.get('temperatures') or {}, raw.get('thresholds') or {}
    if set(temps) != set(tiers) or any(not isinstance(v, (int, float)) or v <= 0 for v in temps.values()):
        raise RouterArtifactError('router needs one positive temperature per tier')
    for target, per_tier in thresholds.items():
        if set(per_tier) != set(tiers) or any(v is not None and not 0 <= v <= 1 for v in per_tier.values()):
            raise RouterArtifactError(f'invalid thresholds for target {target}')
    if not thresholds:
        raise RouterArtifactError('router has no operating thresholds')
    models = raw.get('backend_models') or {}
    if set(models) != set(tiers):
        raise RouterArtifactError('router must name the backend model it was trained for, per tier')
    model_dir = path / 'model'
    if not (model_dir / 'config.json').is_file() or not any(
            (model_dir / n).is_file() for n in ('model.safetensors', 'pytorch_model.bin')):
        raise RouterArtifactError('router model weights or config missing')
    return RouterManifest(path, tiers, models, temps, thresholds, int(raw.get('max_length') or 256),
                          str(raw.get('run_id', '')), raw)


class Scorer(Protocol):
    def score(self, text: str) -> Mapping[str, float]: ...


class DistilBertSuccessScorer:
    """Loads the classifier lazily (torch/transformers are optional) and returns calibrated P(correct)."""

    def __init__(self, manifest: RouterManifest, device: str = 'cpu'):
        self.manifest = manifest
        self.device = device
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:
            raise RouterArtifactError('the success router needs torch and transformers '
                                      '(install the laya or router extra)') from exc
        if device == 'mps' and not torch.backends.mps.is_available():
            self.device = 'cpu'
        model_dir = manifest.path / 'model'
        try:
            self.model = AutoModelForSequenceClassification.from_pretrained(model_dir).to(self.device).eval()
            self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        except (OSError, ValueError, RuntimeError) as exc:
            raise RouterArtifactError('router model could not be loaded') from exc
        if self.model.config.num_labels != len(manifest.tiers):
            raise RouterArtifactError('router model outputs do not match its tiers')

    def score(self, text: str) -> Mapping[str, float]:
        import torch
        encoded = self.tokenizer([text], truncation=True, max_length=self.manifest.max_length,
                                 padding='max_length', return_tensors='pt').to(self.device)
        with torch.inference_mode():
            logits = self.model(**encoded).logits[0].float().cpu().tolist()
        return {tier: 1 / (1 + math.exp(-z / self.manifest.temperatures[tier]))
                for tier, z in zip(self.manifest.tiers, logits)}


class SuccessCascadeRouter:
    name = 'success-cascade'
    version = '1'

    def __init__(self, manifest: RouterManifest, scorer: Scorer, *, target: str,
                 configured_models: Mapping[str, str]):
        mismatched = {t: (manifest.backend_models[t], configured_models.get(t)) for t in manifest.tiers
                      if manifest.backend_models[t] != configured_models.get(t)}
        if mismatched:
            detail = ', '.join(f'{t}: trained for {a!r}, configured {b!r}' for t, (a, b) in mismatched.items())
            raise RouterArtifactError(f'router was trained for different models ({detail}); '
                                      'retrain it on your models or configure the models it was trained for')
        self.manifest = manifest
        self.scorer = scorer
        self.target = target
        self.thresholds = manifest.thresholds_for(target)

    def plan(self, probabilities: Mapping[str, float], eligible: tuple[str, ...]) -> tuple[str, str]:
        """(tier, reason) for given scores; pure so it can be tested and explained."""
        for tier in LOCAL_ORDER:
            if tier not in self.manifest.tiers or tier not in eligible:
                continue
            threshold = self.thresholds[tier]
            if threshold is not None and probabilities[tier] >= threshold:
                return tier, f'P({tier} correct)={probabilities[tier]:.3f} >= {threshold:.3f}'
        if 'frontier' in eligible:
            return 'frontier', 'no cheaper tier cleared its threshold'
        local = [t for t in LOCAL_ORDER if t in eligible]
        if not local:
            raise RoutingError('no eligible tier for the success router')
        return local[-1], ('no cheaper tier cleared its threshold and no frontier model is enabled; '
                           f'kept on the most capable local tier ({local[-1]})')

    async def decide(self, request: RoutingRequest) -> Decision:
        started = time.perf_counter()
        prompt = request.messages[-1]['content']
        try:
            probabilities = await asyncio.to_thread(self.scorer.score, prompt)
        except Exception as exc:
            raise RoutingError('success router inference failed') from exc
        tier, reason = self.plan(probabilities, request.eligible_tiers)
        fallback = reason if 'no frontier model is enabled' in reason else None
        return Decision(tier, self.name, self.version, (time.perf_counter() - started) * 1000,
                        request_id=request.request_id, settings_fingerprint=request.settings_fingerprint,
                        fallback_reason=fallback, probability_event=EVENT,
                        probabilities=dict(probabilities), question_version=f'target-{self.target}',
                        decision_model=f'{self.manifest.raw.get("base_model", "router")}:{self.manifest.run_id}',
                        raw_value=reason)


def build(settings, *, scorer: Scorer | None = None) -> SuccessCascadeRouter:
    if not settings.router_artifact:
        raise RouterArtifactError('set LAYA_GATEWAY_ROUTER_ARTIFACT to a trained router directory')
    manifest = load_manifest(Path(settings.router_artifact))
    scorer = scorer or DistilBertSuccessScorer(manifest, device=settings.router_device)
    return SuccessCascadeRouter(manifest, scorer, target=settings.router_target,
                                configured_models={t: settings.backend(t).model for t in LOCAL_ORDER})
