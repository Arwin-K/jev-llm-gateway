import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

audit_path = Path(__file__).resolve().parents[2] / 'scripts' / 'laya_success_probe_audit.py'
audit_spec = spec_from_file_location('laya_success_probe_audit', audit_path)
audit = module_from_spec(audit_spec)
audit_spec.loader.exec_module(audit)


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))


def scored(prompt_id, small, medium, **extra):
    return {'status': 'scored', 'prompt_id': prompt_id, 'probe': 'laya-success-probe',
            'question_version': 'laya-generator-success-v1', 'probability_event': audit.EVENT,
            'probabilities': {'small': small, 'medium': medium}, 'decision_duration_ms': 5.0,
            'usage': {'input_tokens': 3, 'output_tokens': 0}} | extra


INDEX = {pid: {'split': 'validation', 'task': 'math', 'group_id': pid} for pid in 'abcd'}
OUTCOMES = {'small': {'a': 'correct', 'b': 'incorrect', 'c': 'correct', 'd': 'parse_error'},
            'medium': {'a': 'correct', 'b': 'correct', 'c': 'correct', 'd': 'incorrect'}}


def test_summarize_reports_calibration_discrimination_and_ordering(tmp_path):
    probe = tmp_path / 'probe.jsonl'
    write_jsonl(probe, [scored('a', .9, .8), scored('b', .2, .7), scored('c', .8, .9), scored('d', .1, .3),
                        {'status': 'error', 'prompt_id': 'e', 'probe': 'laya-success-probe',
                         'question_version': 'laya-generator-success-v1', 'error_category': 'RoutingError',
                         'error_message': 'no eligible generator for Laya success questions'}])
    index = INDEX | {'e': {'split': 'validation', 'task': 'math', 'group_id': 'e'}}

    report = audit.summarize(probe, 'validation', index, OUTCOMES, {k: 1 for k in 'abcd'}, repetitions=0)

    small = report['per_tier']['small']
    assert small['success_discrimination']['all']['auc'] == 1
    assert small['calibration']['count'] == 4
    assert small['calibration']['observed_success_rate'] == .5
    assert small['calibration']['constant_base_rate_brier'] == .25
    assert small['prompt_length_comparator_auc'] == .5
    assert report['errors'] == {'RoutingError: no eligible generator for Laya success questions': 1}
    assert report['tier_ordering']['laya_rates_medium_above_small'] == 3
    assert report['tier_ordering']['laya_rates_small_above_medium'] == 1
    assert report['tier_ordering']['observed_medium_correct'] == 3
    assert report['usage_totals'] == {'input_tokens': 12, 'output_tokens': 0}


def test_summarize_rejects_wrong_split_identity_and_duplicates(tmp_path):
    probe = tmp_path / 'probe.jsonl'
    write_jsonl(probe, [scored('a', .5, .5)])
    with pytest.raises(ValueError, match='do not match train split'):
        audit.summarize(probe, 'train', INDEX, OUTCOMES, repetitions=0)
    write_jsonl(probe, [scored('a', .5, .5, question_version='other')])
    with pytest.raises(ValueError, match='identity'):
        audit.summarize(probe, 'validation', INDEX, OUTCOMES, repetitions=0)
    write_jsonl(probe, [scored('a', .5, .5), scored('a', .4, .4)])
    with pytest.raises(ValueError, match='duplicate'):
        audit.summarize(probe, 'validation', INDEX, OUTCOMES, repetitions=0)


def test_small_share_sweep_routes_highest_small_success_first(tmp_path):
    probe = tmp_path / 'probe.jsonl'
    write_jsonl(probe, [scored('a', .9, .1), scored('b', .1, .9)])
    outcomes = {'small': {'a': 'correct', 'b': 'incorrect'}, 'medium': {'a': 'incorrect', 'b': 'correct'}}

    sweep = audit.small_share_sweep(probe, outcomes, shares=(.5,))

    assert sweep['rows'] == [{'small_share': .5, 'small_routed': 1, 'threshold_equivalent': .9,
                              'correct': 2, 'same_share_random_expected_correct': 1.0, 'difference': 1.0}]
