import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[2]


def load_script(name):
    spec = spec_from_file_location(name, root / 'scripts' / f'{name}.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


experiment = load_script('laya_vega_fit_experiment')
audit = load_script('laya_success_probe_audit')


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))


def test_questions_keep_success_wording_per_tier():
    qs = experiment.questions()
    assert set(qs) == {'small_success', 'medium_success'}
    assert all(q['type'] == 'noul' for q in qs.values())
    assert 'qwen2.5:1.5b' in qs['small_success']['instructions']
    assert 'false includes incorrect or unparsable answers' in qs['medium_success']['instructions']


def test_train_rows_label_parse_errors_false_and_skip_unclassified(tmp_path):
    results = tmp_path / 'results.jsonl'
    write_jsonl(results, [
        {'prompt_id': 'a', 'split': 'train', 'tier': 'small', 'outcome': 'correct'},
        {'prompt_id': 'a', 'split': 'train', 'tier': 'medium', 'outcome': 'parse_error'},
        {'prompt_id': 'b', 'split': 'train', 'tier': 'small', 'outcome': 'backend_error'},
        {'prompt_id': 'b', 'split': 'train', 'tier': 'medium', 'outcome': 'correct'},
        {'prompt_id': 'v', 'split': 'validation', 'tier': 'small', 'outcome': 'correct'},
    ])
    outcomes = experiment.load_outcomes([results], 'train')
    rows, skipped = experiment.train_rows(
        [{'prompt_id': 'a', 'prompt': 'A?'}, {'prompt_id': 'b', 'prompt': 'B?'}], outcomes)
    assert rows == [{'prompt_id': 'a', 'state': 'A?',
                     'gold': {'small_success': True, 'medium_success': False}}]
    assert skipped == {'small=backend_error,medium=correct': 1}
    assert 'v' not in outcomes['small']


def test_experiment_refuses_outputs_outside_runs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        experiment.main(['--train-results', 'x', '--validation-results', 'y',
                         '--engine-output', str(tmp_path / 'engine.jsonl'),
                         '--fitted-output', 'runs/fitted.jsonl', '--policy-dir', 'runs/policy',
                         '--report', 'report.json'])


def test_audit_accepts_a_configured_probe_identity(tmp_path):
    probe = tmp_path / 'probe.jsonl'
    write_jsonl(probe, [{'status': 'scored', 'prompt_id': 'a', 'probe': experiment.PROBE,
                         'question_version': experiment.QUESTION_VERSION,
                         'probability_event': audit.EVENT,
                         'probabilities': {'small': .7, 'medium': .9}, 'decision_duration_ms': 1.0,
                         'usage': {'input_tokens': 2, 'output_tokens': 0}},
                        {'status': 'scored', 'prompt_id': 'b', 'probe': experiment.PROBE,
                         'question_version': experiment.QUESTION_VERSION,
                         'probability_event': audit.EVENT,
                         'probabilities': {'small': .2, 'medium': .8}, 'decision_duration_ms': 1.0,
                         'usage': {'input_tokens': 2, 'output_tokens': 0}}])
    index = {pid: {'split': 'validation', 'task': 'math', 'group_id': pid} for pid in 'ab'}
    outcomes = {'small': {'a': 'correct', 'b': 'incorrect'}, 'medium': {'a': 'correct', 'b': 'correct'}}
    with pytest.raises(ValueError, match='identity'):
        audit.summarize(probe, 'validation', index, outcomes, repetitions=0)
    report = audit.summarize(probe, 'validation', index, outcomes, repetitions=0,
                             probe=experiment.PROBE, question_version=experiment.QUESTION_VERSION)
    assert report['per_tier']['small']['success_discrimination']['all']['auc'] == 1
