from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

spec = spec_from_file_location('everyday_router_eval',
                               Path(__file__).resolve().parents[2] / 'scripts' / 'everyday_router_eval.py')
ev = module_from_spec(spec)
spec.loader.exec_module(ev)


def test_route_is_the_cli_cascade_with_frontier_enabled():
    th = {'small': .8, 'medium': .6}
    assert ev.route({'small': .85, 'medium': .1}, th) == 'small'
    assert ev.route({'small': .5, 'medium': .7}, th) == 'medium'
    assert ev.route({'small': .5, 'medium': .5}, th) == 'frontier'
    assert ev.route({'small': .99, 'medium': .7}, {'small': None, 'medium': .6}) == 'medium'


def test_evaluate_splits_domains_and_compares_with_random_same_shares():
    rows = [{'prompt_id': 'b1', 'task': 'math'}, {'prompt_id': 'b2', 'task': 'math'},
            {'prompt_id': 'e1', 'task': 'everyday', 'source': 'casual'},
            {'prompt_id': 'e2', 'task': 'everyday', 'source': 'dolly'},
            {'prompt_id': 'e3', 'task': 'everyday', 'source': 'dolly'},
            {'prompt_id': 'x', 'task': 'everyday', 'source': 'dolly'}]  # no medium outcome: excluded
    outcomes = {'small': {'b1': 'correct', 'b2': 'incorrect', 'e1': 'correct', 'e2': 'incorrect', 'e3': 'incorrect',
                          'x': 'correct'},
                'medium': {'b1': 'correct', 'b2': 'correct', 'e1': 'correct', 'e2': 'correct', 'e3': 'incorrect'}}
    probs = {'b1': {'small': .9, 'medium': .9}, 'b2': {'small': .2, 'medium': .7},
             'e1': {'small': .95, 'medium': .9}, 'e2': {'small': .3, 'medium': .8}, 'e3': {'small': .1, 'medium': .2},
             'x': {'small': .9, 'medium': .9}}
    out = ev.evaluate(rows, probs, outcomes, {'0.90': {'small': .85, 'medium': .6}})
    assert set(out) == {'benchmark', 'everyday', 'everyday/casual', 'everyday/dolly'}
    every = out['everyday']
    assert every['prompts'] == 3
    t = every['targets']['0.90']
    assert t['share'] == pytest.approx({'small': 1 / 3, 'medium': 1 / 3, 'frontier': 1 / 3})
    assert t['kept_accuracy'] == 1.0 and t['small_kept_accuracy'] == 1.0
    # random with one small and one medium pick: base accuracies 1/3 and 2/3 -> (1/3 + 2/3) / 2
    assert t['random_same_shares_kept_accuracy'] == pytest.approx(0.5)
    assert out['benchmark']['aurc']['medium'] == 0.0
