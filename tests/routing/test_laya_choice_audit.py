import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

audit_path = Path(__file__).resolve().parents[2] / 'scripts' / 'laya_choice_routing_audit.py'
audit_spec = spec_from_file_location('laya_choice_routing_audit', audit_path)
audit = module_from_spec(audit_spec)
audit_spec.loader.exec_module(audit)


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))


def decision(prompt_id, p_medium, tier='medium', policy='laya-choice'):
    return {'status': 'selected', 'prompt_id': prompt_id,
            'selection': {'prompt_id': prompt_id, 'policy': policy, 'tier': tier,
                          'decision_duration_ms': 10.0},
            'probabilities': {'small': 1 - p_medium, 'medium': p_medium},
            'usage': {'input_tokens': 7, 'output_tokens': 0}}


def test_auc_handles_perfect_reversed_tied_and_single_class():
    assert audit.auc([.1, .2, .8, .9], [False, False, True, True]) == 1
    assert audit.auc([.9, .8, .2, .1], [False, False, True, True]) == 0
    assert audit.auc([.5, .5, .5, .5], [False, True, False, True]) == .5
    assert audit.auc([.1, .2], [True, True]) is None


def test_load_outcomes_applies_override_and_rejects_absent_target(tmp_path):
    results = tmp_path / 'results.jsonl'
    write_jsonl(results, [{'prompt_id': 'v1', 'split': 'validation', 'tier': 'medium', 'outcome': 'blocked'},
                          {'prompt_id': 't1', 'split': 'train', 'tier': 'medium', 'outcome': 'correct'}])
    outcomes = audit.load_outcomes([results], 'validation',
                                   [{'prompt_id': 'v1', 'tier': 'medium', 'outcome': 'incorrect'}])
    assert outcomes == {'small': {}, 'medium': {'v1': 'incorrect'}}
    with pytest.raises(ValueError, match='absent'):
        audit.load_outcomes([results], 'validation',
                            [{'prompt_id': 'v9', 'tier': 'medium', 'outcome': 'incorrect'}])


def test_summarize_joins_outcomes_and_checks_identity(tmp_path):
    decisions = tmp_path / 'decisions.jsonl'
    index = {pid: {'split': 'validation', 'task': 'math', 'group_id': pid} for pid in ('a', 'b', 'c')}
    outcomes = {'small': {'a': 'incorrect', 'b': 'correct', 'c': 'blocked'},
                'medium': {'a': 'correct', 'b': 'correct', 'c': 'correct'}}
    write_jsonl(decisions, [decision('a', .7), decision('b', .4, 'small'), decision('c', .6)])

    report = audit.summarize(decisions, 'validation', index, outcomes, {'a': 1, 'b': 9, 'c': 5},
                             repetitions=0)

    assert report['selected_tiers'] == {'medium': 2, 'small': 1}
    assert report['saved_outcomes_if_routed']['laya_choice'] == {'correct': 3}
    assert report['saved_outcomes_if_routed']['always_small'] == {'incorrect': 1, 'correct': 1, 'blocked': 1}
    assert report['discrimination_population'] == {'joined_both_tiers_classified': 2,
                                                   'excluded': {'small=blocked,medium=correct': 1}}
    assert report['laya_p_medium_discrimination']['all']['small_not_correct']['auc'] == 1
    assert report['prompt_length_comparator_discrimination']['all']['small_not_correct']['auc'] == 0
    assert report['usage_totals'] == {'input_tokens': 21, 'output_tokens': 0}

    with pytest.raises(ValueError, match='do not match train split'):
        audit.summarize(decisions, 'train', index, outcomes, repetitions=0)
    write_jsonl(decisions, [decision('a', .7), decision('a', .6)])
    with pytest.raises(ValueError, match='duplicate'):
        audit.summarize(decisions, 'validation', index, outcomes, repetitions=0)
    write_jsonl(decisions, [decision('a', .7, policy='prompted-small')])
    with pytest.raises(ValueError, match='non-laya-choice'):
        audit.summarize(decisions, 'validation', index, outcomes, repetitions=0)


def test_share_sweep_compares_ranked_routing_with_same_share_random(tmp_path):
    decisions = tmp_path / 'decisions.jsonl'
    write_jsonl(decisions, [decision('a', .9), decision('b', .1)])
    outcomes = {'small': {'a': 'incorrect', 'b': 'correct'}, 'medium': {'a': 'correct', 'b': 'incorrect'}}

    sweep = audit.share_sweep(decisions, outcomes, shares=(.5,))

    assert sweep['rows'] == [{'medium_share': .5, 'medium_routed': 1, 'correct': 2,
                              'same_share_random_expected_correct': 1.0, 'difference': 1.0}]
