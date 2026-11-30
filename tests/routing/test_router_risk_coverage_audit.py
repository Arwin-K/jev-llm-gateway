import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

spec = spec_from_file_location('router_risk_coverage_audit',
                               Path(__file__).resolve().parents[2] / 'scripts' / 'router_risk_coverage_audit.py')
audit = module_from_spec(spec)
spec.loader.exec_module(audit)


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows))


@pytest.fixture
def fixture_files(tmp_path):
    ids = ['a', 'b', 'c', 'd']
    write_jsonl(tmp_path / 'index.jsonl', [{'prompt_id': p, 'split': 'validation', 'task': 'math', 'group_id': p}
                                           for p in ids] + [{'prompt_id': 't', 'split': 'train', 'task': 'math',
                                                             'group_id': 't'}])
    write_jsonl(tmp_path / 'manifest.jsonl', [{'prompt_id': p, 'prompt': 'x' * (i + 1)} for i, p in enumerate(ids)])
    (tmp_path / 'rescore.json').write_text(json.dumps({'source_prompt_id': 'mbpp:401',
                                                       'corrected_classification': {'outcome': 'incorrect'}}))
    rows = []
    for p, small, medium in (('a', 'correct', 'correct'), ('b', 'correct', 'correct'),
                             ('c', 'incorrect', 'correct'), ('d', 'parse_error', 'incorrect')):
        rows += [{'prompt_id': p, 'split': 'validation', 'tier': 'small', 'outcome': small},
                 {'prompt_id': p, 'split': 'validation', 'tier': 'medium', 'outcome': medium}]
    rows.append({'prompt_id': 'mbpp:401', 'split': 'validation', 'tier': 'medium', 'outcome': 'blocked'})
    write_jsonl(tmp_path / 'results.jsonl', rows)
    good = [{'status': 'scored', 'prompt_id': p, 'probabilities': {'small': s, 'medium': m}}
            for p, s, m in (('a', .9, .9), ('b', .8, .8), ('c', .2, .7), ('d', .1, .1))]
    write_jsonl(tmp_path / 'good.jsonl', good)
    write_jsonl(tmp_path / 'partial.jsonl', good[:3])
    return tmp_path


def run(tmp_path, *predictions, output='out.json'):
    args = ['--index', str(tmp_path / 'index.jsonl'), '--manifest', str(tmp_path / 'manifest.jsonl'),
            '--rescore', str(tmp_path / 'rescore.json'), '--validation-results', str(tmp_path / 'results.jsonl'),
            '--reps', '0', '--run-id', 'fixture', '--output', str(tmp_path / output)]
    for p in predictions:
        args += ['--prediction', p]
    audit.main(args)
    return json.loads((tmp_path / output).read_text())


def test_audit_scores_routers_and_adds_length_comparator(fixture_files):
    report = run(fixture_files, f'perfect={fixture_files / "good.jsonl"}')
    small = report['tiers']['small']['perfect']
    assert small['aurc_skill'] == 1
    assert small['coverage_at_accuracy']['0.95']['coverage'] == .5
    assert 'prompt_length_comparator' in report['tiers']['medium']
    assert report['tiers']['medium']['perfect']['coverage_at_accuracy']['0.95']['coverage'] == .75


def test_audit_requires_every_validation_prompt_and_exclusive_output(fixture_files):
    with pytest.raises(ValueError, match='one scored record'):
        run(fixture_files, f'partial={fixture_files / "partial.jsonl"}')
    run(fixture_files, f'perfect={fixture_files / "good.jsonl"}', output='once.json')
    with pytest.raises(SystemExit):
        run(fixture_files, f'perfect={fixture_files / "good.jsonl"}', output='once.json')
