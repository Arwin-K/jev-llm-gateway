import json
import zipfile
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
spec = spec_from_file_location('everyday_colab', SCRIPTS / 'everyday_colab.py')
colab = module_from_spec(spec)
spec.loader.exec_module(colab)


def results_zip(tmp_path, files, name='results.zip'):
    out = tmp_path / name
    colab.write_zip(out, files, {'kind': colab.RESULTS_KIND, 'git_revision': 'abc'})
    return out


def test_zip_round_trip_verifies_every_hash(tmp_path):
    files = {'runs/a.jsonl': b'{"x": 1}\n', 'evidence/r.json': b'{}'}
    index, read = colab.read_zip(results_zip(tmp_path, files), colab.RESULTS_KIND, ('runs/', 'evidence/'))
    assert read == files and index['files']['runs/a.jsonl'] == colab.sha256(files['runs/a.jsonl'])
    with pytest.raises(ValueError, match='expected a everyday-colab-bundle'):
        colab.read_zip(tmp_path / 'results.zip', colab.BUNDLE_KIND, ('runs/',))


def test_tampered_or_unexpected_entries_are_rejected(tmp_path):
    out = results_zip(tmp_path, {'runs/a.jsonl': b'one\n'})
    with zipfile.ZipFile(out, 'a') as archive:
        archive.writestr('runs/extra.jsonl', b'not indexed')
    with pytest.raises(ValueError, match='differ from INDEX'):
        colab.read_zip(out, colab.RESULTS_KIND, ('runs/',))

    bad = tmp_path / 'bad.zip'
    with zipfile.ZipFile(bad, 'x') as archive:
        archive.writestr('runs/a.jsonl', b'changed\n')
        archive.writestr('INDEX.json', json.dumps({'kind': colab.RESULTS_KIND, 'files': {'runs/a.jsonl': colab.sha256(b'one\n')}}))
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        colab.read_zip(bad, colab.RESULTS_KIND, ('runs/',))

    for name in ('../etc/passwd', '/abs/runs/x', 'runs/../../x', 'src/evil.py'):
        assert not colab.safe_name(name, ('runs/', 'evidence/'))


def test_answer_gaps_lists_missing_prompts_and_rejects_other_models():
    manifest = [{'prompt_id': 'a'}, {'prompt_id': 'b'}]
    rows = {'small': [{'prompt_id': 'a', 'status': 'ok', 'model': 'qwen2.5:1.5b'},
                      {'prompt_id': 'b', 'status': 'error', 'model': 'qwen2.5:1.5b'}],
            'medium': [{'prompt_id': p, 'status': 'ok', 'model': 'qwen2.5:7b'} for p in 'ab']}
    assert colab.answer_gaps(manifest, rows) == {'small': ['b'], 'medium': []}
    rows['medium'][0]['model'] = 'llama3:8b'
    with pytest.raises(ValueError, match='expected qwen2.5:7b'):
        colab.answer_gaps(manifest, rows)


def test_unpack_writes_new_files_skips_identical_and_never_overwrites(tmp_path, capsys):
    root = tmp_path / 'repo'
    (root / 'runs').mkdir(parents=True)
    (root / 'runs' / 'same.jsonl').write_bytes(b'same\n')
    out = results_zip(tmp_path, {'runs/same.jsonl': b'same\n', 'runs/model/config.json': b'{}'})
    colab.main(['unpack', str(out), '--root', str(root)])
    assert (root / 'runs/model/config.json').read_bytes() == b'{}'
    assert '"source_revision": "abc"' in capsys.readouterr().out

    (root / 'runs' / 'same.jsonl').write_bytes(b'different\n')
    (root / 'runs/model/config.json').unlink()
    with pytest.raises(SystemExit, match='overwrite'):
        colab.main(['unpack', str(out), '--root', str(root)])
    assert not (root / 'runs/model/config.json').exists()  # checked before anything is written


def test_results_only_packs_runs_and_evidence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'runs' / 'model').mkdir(parents=True)
    (tmp_path / 'runs' / 'model' / 'w.bin').write_bytes(b'w')
    (tmp_path / 'env.json').write_text(json.dumps({'gpu': 'T4', 'kind': 'overridden'}))
    colab.main(['results', '--files', 'runs/model', '--meta', 'env.json', '--output', 'out.zip'])
    index, files = colab.read_zip(tmp_path / 'out.zip', colab.RESULTS_KIND, ('runs/',))
    assert files == {'runs/model/w.bin': b'w'} and index['gpu'] == 'T4'
    (tmp_path / 'notes.txt').write_text('x')
    with pytest.raises(SystemExit, match='under runs/'):
        colab.main(['results', '--files', 'notes.txt', '--output', 'out2.zip'])


def test_pack_accepts_only_the_listed_unanswered_prompts(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'runs').mkdir()
    manifest = [{'prompt_id': p} for p in ('a', 'b')]
    (tmp_path / 'runs/everyday-manifest-r.jsonl').write_text('\n'.join(json.dumps(r) for r in manifest))
    (tmp_path / 'runs/everyday-answers-small-r.jsonl').write_text('\n'.join(json.dumps(r) for r in [
        {'prompt_id': 'a', 'status': 'ok', 'model': 'qwen2.5:1.5b'},
        {'prompt_id': 'b', 'status': 'error', 'model': 'qwen2.5:1.5b', 'error': 'HTTPError: 500'}]))
    (tmp_path / 'runs/everyday-answers-medium-r.jsonl').write_text('\n'.join(
        json.dumps({'prompt_id': p, 'status': 'ok', 'model': 'qwen2.5:7b'}) for p in 'ab'))
    (tmp_path / 'runs/day2-manifest.jsonl').write_text('{}')
    (tmp_path / 'runs/t.jsonl').write_text('{}')
    monkeypatch.setattr(colab, 'git', lambda *a: b'' if a[0] == 'status' else b'rev\n' if a[0] == 'rev-parse' else b'src')
    monkeypatch.setattr(colab, 'ollama_facts', lambda url: ('0.40.16', {m: 'sha256:' + m for m in
                                                                        ('qwen2.5:1.5b', 'qwen2.5:7b', 'phi4:14b')}))
    base = ['pack', '--everyday-run', 'r', '--train-results', 'runs/t.jsonl']
    with pytest.raises(SystemExit, match='small missing 1'):
        colab.main([*base, '--output', 'runs/b1.zip'])
    with pytest.raises(SystemExit, match='do have answers'):
        colab.main([*base, '--allow-unanswered', 'b', 'a', '--output', 'runs/b2.zip'])
    colab.main([*base, '--allow-unanswered', 'b', '--output', 'runs/b3.zip'])
    index, _ = colab.read_zip(tmp_path / 'runs/b3.zip', colab.BUNDLE_KIND, ('runs/', 'scripts/'))
    assert index['unanswered'] == {'small': {'b': 'HTTPError: 500'}}
