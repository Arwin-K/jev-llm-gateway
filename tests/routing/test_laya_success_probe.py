import asyncio
import pytest

from laya_gateway.config import from_env
from laya_gateway.evaluation.records import Prompt
from laya_gateway.routing import laya_success_probe as probe
from laya_gateway.routing.admission import request_for
from laya_gateway.routing.laya_runtime import LayaRuntime
from laya_gateway.routing.laya_threshold import LayaThresholdRouter


class FakeLayaRouter:
    def __init__(self, answers):
        self.answers = answers
        self.calls = []
        self.loaded = ()

    def predict(self, state, questions, *, model):
        self.calls.append((state, questions))
        return {'routing': {'model': model}, 'answers': self.answers,
                'usage': {'input_tokens': 11, 'output_tokens': 0}}


def prompt(prompt_id, text='2+2?'):
    return Prompt(prompt_id=prompt_id, task='math', split='validation', dataset='x',
                  dataset_revision='d', source_split='train', source_id=prompt_id,
                  source_revision='s', group_id=prompt_id, template_fingerprint='t', prompt=text)


def noul(value):
    return {'type': 'noul', 'noul': value}


def test_probe_records_success_probabilities_without_choosing_a_tier():
    fake = FakeLayaRouter({'small': noul(.3), 'medium': noul(.8)})
    settings = from_env()
    records = asyncio.run(probe.collect([prompt('a'), prompt('b')], settings, max_decisions=1,
                                        runtime=LayaRuntime(settings, router=fake)))
    assert len(records) == 1 and len(fake.calls) == 1
    record = records[0]
    assert record['status'] == 'scored'
    assert record['probabilities'] == {'small': .3, 'medium': .8}
    assert record['probability_event'] == 'specified generator answer externally scores correct'
    assert record['question_version'] == 'laya-generator-success-v1'
    assert record['eligible_tiers'] == ['small', 'medium']
    assert 'tier' not in record and 'selection' not in record
    state, questions = fake.calls[0]
    assert set(questions) == {'small', 'medium'}
    assert state['question_version'] == 'laya-generator-success-v1'


def test_probe_asks_the_same_questions_as_the_threshold_router():
    settings = from_env()
    probe_fake = FakeLayaRouter({'small': noul(.6), 'medium': noul(.9)})
    router_fake = FakeLayaRouter({'small': noul(.6), 'medium': noul(.9)})
    asyncio.run(probe.collect([prompt('a')], settings, max_decisions=1,
                              runtime=LayaRuntime(settings, router=probe_fake)))
    router = LayaThresholdRouter(settings, LayaRuntime(settings, router=router_fake),
                                 {'small': .5, 'medium': .5, 'frontier': 1.}, selection_id='fixture')
    request = request_for(settings, ({'role': 'user', 'content': '2+2?'},), settings.max_output_tokens, 'a')
    decision = asyncio.run(router.decide(request))
    assert decision.tier == 'small'
    assert probe_fake.calls[0][1] == router_fake.calls[0][1]
    assert probe_fake.calls[0][0] == router_fake.calls[0][0]


def test_probe_records_invalid_answers_and_ineligible_prompts_as_errors():
    settings = from_env()
    fake = FakeLayaRouter({'small': {'type': 'choice'}, 'medium': noul(.5)})
    records = asyncio.run(probe.collect([prompt('bad')], settings, max_decisions=1,
                                        runtime=LayaRuntime(settings, router=fake)))
    assert records[0]['status'] == 'error'
    assert records[0]['error_category'] == 'RoutingError'
    assert records[0]['cause_category'] == 'KeyError'

    long_prompt = prompt('long', 'x' * 10_000)
    records = asyncio.run(probe.collect([long_prompt], settings, max_decisions=1,
                                        runtime=LayaRuntime(settings, router=fake)))
    assert records[0]['status'] == 'error'
    assert records[0]['eligible_tiers'] == []
    assert records[0]['error_message'] == 'no eligible generator for Laya success questions'


def test_probe_cli_refuses_existing_output_before_any_laya_call(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'runs').mkdir()
    existing = tmp_path / 'runs' / 'probe.jsonl'
    existing.write_text('keep\n')
    manifest = tmp_path / 'manifest.jsonl'
    manifest.write_text(prompt('a').model_dump_json() + '\n')
    called = []
    monkeypatch.setattr(probe, 'collect', lambda *a, **k: called.append(1))
    with pytest.raises(SystemExit):
        probe.main(['--manifest', str(manifest), '--max-prompts', '1', '--max-decisions', '1',
                    '--output', 'runs/probe.jsonl'])
    assert existing.read_text() == 'keep\n' and not called
    with pytest.raises(SystemExit):
        probe.main(['--manifest', str(manifest), '--max-prompts', '1', '--max-decisions', '1',
                    '--output', str(tmp_path / 'elsewhere.jsonl')])
