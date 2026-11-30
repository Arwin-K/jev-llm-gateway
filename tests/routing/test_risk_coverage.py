import math
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

spec = spec_from_file_location('risk_coverage', Path(__file__).resolve().parents[2] / 'scripts' / 'risk_coverage.py')
rc = module_from_spec(spec)
spec.loader.exec_module(rc)


def test_perfect_ordering_reaches_oracle_and_full_skill():
    correct = [True, True, False, False]
    perfect = rc.summary([.9, .8, .2, .1], correct)
    assert math.isclose(perfect['aurc'], perfect['oracle_aurc'])
    assert math.isclose(perfect['aurc_skill'], 1)
    assert perfect['coverage_at_accuracy']['0.95'] == {'coverage': .5, 'threshold': .8, 'kept_accuracy': 1.0}


def test_constant_scores_equal_random_aurc_and_zero_skill():
    correct = [True, False, True, False]
    flat = rc.summary([.5] * 4, correct)
    # With one tie group, errors are spread evenly, so risk is the base rate at every step.
    assert math.isclose(flat['aurc'], .5)
    assert math.isclose(flat['aurc_skill'], 0)
    assert flat['coverage_at_accuracy']['0.90'] == {'coverage': 0.0, 'threshold': None, 'kept_accuracy': None}


def test_reversed_ordering_is_worse_than_random():
    correct = [True, True, False, False]
    assert rc.aurc([.1, .2, .8, .9], correct) > .5
    assert rc.summary([.1, .2, .8, .9], correct)['aurc_skill'] < 0


def test_boundary_points_only_split_between_distinct_scores():
    points = rc.boundary_points([.9, .9, .4], [True, False, True])
    assert points == [(.9, 2 / 3, .5), (.4, 1.0, 1 / 3)]


def test_inputs_are_validated():
    with pytest.raises(ValueError):
        rc.aurc([], [])
    with pytest.raises(ValueError):
        rc.aurc([.1], [True, False])
