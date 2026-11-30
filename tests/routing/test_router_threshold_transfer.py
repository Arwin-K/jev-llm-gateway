from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location('router_threshold_transfer',
                               Path(__file__).resolve().parents[2] / 'scripts' / 'router_threshold_transfer.py')
transfer = module_from_spec(spec)
spec.loader.exec_module(transfer)

OUTCOMES = {'small': {'a': 'correct', 'b': 'incorrect', 'c': 'correct', 'd': 'parse_error'},
            'medium': {'a': 'correct', 'b': 'correct', 'c': 'incorrect', 'd': 'incorrect'}}
PRED = {'a': {'small': .9, 'medium': .9}, 'b': {'small': .2, 'medium': .8},
        'c': {'small': .7, 'medium': .3}, 'd': {'small': .1, 'medium': .1}}


def test_realized_applies_a_fixed_threshold():
    assert transfer.realized(PRED, OUTCOMES, 'small', .7) == {'n': 4, 'kept': 2, 'coverage': .5, 'kept_accuracy': 1.0}
    assert transfer.realized(PRED, OUTCOMES, 'small', None)['kept'] == 0


def test_cascade_routes_small_then_medium_then_frontier():
    out = transfer.cascade(PRED, OUTCOMES, t_small=.7, t_medium=.5)
    assert (out['small']['count'], out['medium']['count'], out['frontier']['count']) == (2, 1, 1)
    assert out['local_share'] == .75
    assert out['local_kept_accuracy'] == 1.0
    assert out['always_medium_accuracy'] == .5


def test_cascade_without_thresholds_escalates_everything():
    out = transfer.cascade(PRED, OUTCOMES, None, None)
    assert out['frontier']['share'] == 1.0 and out['local_kept_accuracy'] is None
