import asyncio
import json
from dataclasses import replace

import httpx
import pytest

from laya_gateway import cli
from laya_gateway.budget import FrontierBudget
from laya_gateway.chat import complete_local, decide
from laya_gateway.config import from_env
from laya_gateway.routing import success_router as sr
from laya_gateway.routing.admission import request_for
from laya_gateway.transport import BackendTransport


def make_artifact(tmp_path, **overrides):
    manifest = {'artifact_kind': sr.ARTIFACT_KIND, 'format_version': 1, 'run_id': 'fixture',
                'base_model': 'distilbert', 'max_length': 32, 'tiers': ['small', 'medium'],
                'backend_models': {'small': 'qwen2.5:1.5b', 'medium': 'qwen2.5:7b'},
                'temperatures': {'small': 1.0, 'medium': 1.0},
                'thresholds': {'0.90': {'small': 0.9, 'medium': 0.7}, '0.95': {'small': None, 'medium': 0.92}}}
    manifest.update(overrides)
    (tmp_path / 'model').mkdir(exist_ok=True)
    (tmp_path / 'model' / 'config.json').write_text('{}')
    (tmp_path / 'model' / 'model.safetensors').write_bytes(b'0')
    (tmp_path / 'router.json').write_text(json.dumps(manifest))
    return tmp_path


class FakeScorer:
    def __init__(self, small, medium):
        self.values = {'small': small, 'medium': medium}

    def score(self, text):
        return dict(self.values)


def settings_for(path, **overrides):
    return replace(from_env(), router_policy='success-cascade', router_artifact=str(path), **overrides)


def router(tmp_path, small, medium, **overrides):
    return sr.build(settings_for(make_artifact(tmp_path), **overrides), scorer=FakeScorer(small, medium))


def frontier_settings(tmp_path, monkeypatch):
    monkeypatch.setenv('LAYA_GATEWAY_FRONTIER_API_KEY', 'test-key')
    base = settings_for(make_artifact(tmp_path))
    return replace(base, frontier=replace(base.frontier, model='frontier-model'),
                   frontier_max_requests=5, frontier_max_tokens=100000, frontier_max_usd=1.0,
                   frontier_input_usd_per_million=1.0, frontier_output_usd_per_million=2.0)


def test_manifest_validation_rejects_bad_artifacts(tmp_path):
    make_artifact(tmp_path)
    assert sr.load_manifest(tmp_path).tiers == ('small', 'medium')
    for bad in ({'artifact_kind': 'other'}, {'tiers': ['frontier']}, {'temperatures': {'small': 1.0}},
                {'thresholds': {'0.90': {'small': 2.0, 'medium': .5}}}, {'thresholds': {}}):
        make_artifact(tmp_path, **bad)
        with pytest.raises(sr.RouterArtifactError):
            sr.load_manifest(tmp_path)
    make_artifact(tmp_path)
    (tmp_path / 'model' / 'model.safetensors').unlink()
    with pytest.raises(sr.RouterArtifactError, match='weights'):
        sr.load_manifest(tmp_path)


def test_router_refuses_models_it_was_not_trained_for(tmp_path):
    settings = settings_for(make_artifact(tmp_path))
    settings = replace(settings, medium=replace(settings.medium, model='llama3:8b'))
    with pytest.raises(sr.RouterArtifactError, match='trained for different models'):
        sr.build(settings, scorer=FakeScorer(.5, .5))


def test_plan_walks_cheapest_tier_first_then_frontier(tmp_path):
    r = router(tmp_path, 0, 0)
    assert r.plan({'small': .95, 'medium': .99}, ('small', 'medium', 'frontier'))[0] == 'small'
    assert r.plan({'small': .5, 'medium': .75}, ('small', 'medium', 'frontier'))[0] == 'medium'
    assert r.plan({'small': .5, 'medium': .5}, ('small', 'medium', 'frontier'))[0] == 'frontier'
    tier, reason = r.plan({'small': .5, 'medium': .5}, ('small', 'medium'))
    assert tier == 'medium' and 'no frontier model is enabled' in reason
    # Ineligible tiers (for example over their context limit) are skipped.
    assert r.plan({'small': .95, 'medium': .99}, ('medium', 'frontier'))[0] == 'medium'


def test_target_selects_threshold_set_and_none_disables_a_tier(tmp_path):
    r = router(tmp_path, 0, 0, router_target='0.95')
    assert r.plan({'small': .99, 'medium': .93}, ('small', 'medium', 'frontier'))[0] == 'medium'
    with pytest.raises(sr.RouterArtifactError, match='no thresholds for target 0.80'):
        router(tmp_path, 0, 0, router_target='0.80')


def test_decision_records_probabilities_reason_and_fallback(tmp_path):
    r = router(tmp_path, .2, .5)
    settings = settings_for(tmp_path)
    request = request_for(settings, ({'role': 'user', 'content': 'hard prompt'},), 64, 'rid')
    decision = asyncio.run(r.decide(request))
    assert decision.tier == 'medium' and decision.policy == 'success-cascade'
    assert decision.probabilities == {'small': .2, 'medium': .5}
    assert decision.fallback_reason and 'no frontier model is enabled' in decision.fallback_reason


class RecordingTransport:
    def __init__(self):
        self.calls = []

    async def complete(self, backend, payload):
        self.calls.append((backend, payload))
        return {'choices': [{'message': {'content': f'answer from {backend.tier}'}}]}

    async def close(self):
        pass


def test_auto_chat_keeps_confident_prompts_local(tmp_path):
    settings = settings_for(make_artifact(tmp_path))
    transport = RecordingTransport()
    result = asyncio.run(complete_local(settings, 'easy', router=sr.build(settings, scorer=FakeScorer(.2, .8)),
                                        transport=transport))
    assert result.tier == 'medium' and result.answer == 'answer from medium'
    assert transport.calls[0][0] == settings.medium and result.decision.policy == 'success-cascade'


def test_auto_chat_escalates_to_enabled_frontier_with_budget_and_key(tmp_path, monkeypatch):
    settings = frontier_settings(tmp_path, monkeypatch)
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'choices': [{'message': {'content': 'frontier answer'}}]})

    async def run():
        transport = BackendTransport(5, transport=httpx.MockTransport(handler))
        budget = FrontierBudget(settings)
        result = await complete_local(settings, 'hard', router=sr.build(settings, scorer=FakeScorer(.1, .2)),
                                      transport=transport, budget=budget)
        await transport.close()
        return result, budget
    result, budget = asyncio.run(run())
    assert result.tier == 'frontier' and result.answer == 'frontier answer'
    assert seen[0].url.host == 'api.openai.com' and seen[0].headers['authorization'] == 'Bearer test-key'
    assert budget.requests == 1


def test_frontier_budget_refusal_and_disabled_frontier_are_explicit(tmp_path, monkeypatch):
    settings = frontier_settings(tmp_path, monkeypatch)
    tight = replace(settings, frontier_max_requests=1)
    budget = FrontierBudget(tight)
    asyncio.run(budget.reserve([{'role': 'user', 'content': 'x'}], 16))
    with pytest.raises(ValueError, match='frontier request refused'):
        asyncio.run(complete_local(tight, 'hard', router=sr.build(tight, scorer=FakeScorer(.1, .1)),
                                   transport=RecordingTransport(), budget=budget))
    with pytest.raises(ValueError, match='frontier is not enabled'):
        asyncio.run(complete_local(settings_for(tmp_path), 'hard', tier='frontier', transport=RecordingTransport()))


def test_route_command_prints_decision_without_generating(tmp_path, monkeypatch, capsys):
    settings = settings_for(make_artifact(tmp_path))
    monkeypatch.setattr('laya_gateway.config.from_env', lambda: settings)

    async def fake_decide(s, prompt, max_tokens, **kwargs):
        return await decide(s, prompt, max_tokens, router=sr.build(s, scorer=FakeScorer(.95, .99)))
    monkeypatch.setattr('laya_gateway.chat.decide', fake_decide)
    assert cli.main(['route', 'What is 2+2?']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out['tier'] == 'small' and out['policy'] == 'success-cascade'
    assert out['probabilities'] == {'small': .95, 'medium': .99} and out['frontier_enabled'] is False


def test_describe_route_explains_auto_and_explicit_choices(tmp_path):
    r = router(tmp_path, .2, .5)
    settings = settings_for(tmp_path)
    request = request_for(settings, ({'role': 'user', 'content': 'x'},), 16, 'rid')
    decision = asyncio.run(r.decide(request))
    text = cli.describe_route('medium', 'qwen2.5:7b', decision)
    assert text.startswith('route: medium (qwen2.5:7b) via success-cascade') and 'no frontier' in text
    assert cli.describe_route('small', 'qwen2.5:1.5b', None) == 'route: small (qwen2.5:1.5b) [explicit]'
