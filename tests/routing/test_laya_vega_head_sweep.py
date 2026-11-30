import math
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location('laya_vega_head_sweep',
                               Path(__file__).resolve().parents[2] / 'scripts' / 'laya_vega_head_sweep.py')
sweep = module_from_spec(spec)
spec.loader.exec_module(sweep)


def test_fold_assignment_is_deterministic_and_group_aware():
    assert sweep.fold_of('group-a', 5) == sweep.fold_of('group-a', 5)
    assert {sweep.fold_of(f'g{i}', 5) for i in range(200)} == set(range(5))


def test_log_loss_matches_definition_and_clamps():
    assert math.isclose(sweep.log_loss([.8, .2], [True, False]), -math.log(.8))
    assert sweep.log_loss([1.0, 0.0], [True, False]) < 1e-6
    assert sweep.log_loss([0.0], [True]) < 20


def test_temperature_softens_overconfident_predictions():
    # Half right at 0.99 and half wrong at 0.99: the best single temperature flattens toward 0.5.
    probs = [.99] * 10
    labels = [True] * 5 + [False] * 5
    t = sweep.fit_temperature(probs, labels)
    assert t > 10
    assert abs(sweep.apply_temperature([.99], t)[0] - .5) < .05


def test_temperature_keeps_well_calibrated_predictions():
    probs = [.9] * 9 + [.9] + [.1] * 9 + [.1]
    labels = [True] * 9 + [False] + [False] * 9 + [True]
    assert abs(sweep.fit_temperature(probs, labels) - 1) < .1


class _Head:
    def __init__(self, W):
        self.W, self.b = W, [0.0]


def test_finite_head_rejects_diverged_weights():
    np = __import__('pytest').importorskip('numpy')
    assert sweep.finite_head(_Head(np.array([[1.0, 2.0]])))
    assert not sweep.finite_head(_Head(np.array([[np.inf, 0.0]])))
    assert not sweep.finite_head(_Head(np.array([[np.nan, 0.0]])))
