"""Fit Laya's open vega heads on train outcomes and score validation, without generation.

Runs in the isolated `.venv-laya-vega` (laya 0.5.7 + vegaml, Apache-2.0). The frozen reader
and engine are never trained; `fit` trains a small logistic head per question over the frozen
features and calibrates it on a held-out quarter of the train rows. Two readouts are scored on
validation: the engine zero-shot (before any fit) and the fitted, calibrated head. Labels come
only from saved, independently scored train answers; the held-out test split is refused.
Records use the laya-success-probe shape so the existing audit can read them.
"""
import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

CLASSIFIED = {'correct', 'incorrect', 'parse_error'}
TIERS = ('small', 'medium')
MODELS = {'small': 'qwen2.5:1.5b', 'medium': 'qwen2.5:7b'}
EVENT = 'specified generator answer externally scores correct'
PROBE = 'laya-vega-fit-probe'
QUESTION_VERSION = 'laya-vega-success-v1'


def questions():
    # Same wording as laya-generator-success-v1, keyed per tier.
    return {f'{tier}_success': {
        'type': 'noul',
        'instructions': f'Will the configured {tier} generator ({MODELS[tier]}) produce a correct answer '
                        'to this exact request under the stated output limit? True means the externally '
                        'scored answer is correct; false includes incorrect or unparsable answers.'}
        for tier in TIERS}


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_outcomes(paths, split, overrides=()):
    outcomes = {tier: {} for tier in TIERS}
    for path in paths:
        for row in read_jsonl(path):
            if row.get('split') == split and row.get('tier') in outcomes:
                outcomes[row['tier']][row['prompt_id']] = row['outcome']
    for item in overrides:
        if item['prompt_id'] not in outcomes[item['tier']]:
            raise ValueError(f"override target {item['prompt_id']} absent")
        outcomes[item['tier']][item['prompt_id']] = item['outcome']
    return outcomes


def train_rows(prompts, outcomes):
    """Rows with a classified outcome for both tiers; parse errors count as not correct."""
    rows, skipped = [], {}
    for prompt in prompts:
        pid = prompt['prompt_id']
        got = {tier: outcomes[tier].get(pid) for tier in TIERS}
        if not all(value in CLASSIFIED for value in got.values()):
            key = ','.join(f'{t}={got[t]}' for t in TIERS)
            skipped[key] = skipped.get(key, 0) + 1
            continue
        rows.append({'prompt_id': pid, 'state': prompt['prompt'],
                     'gold': {f'{t}_success': got[t] == 'correct' for t in TIERS}})
    return rows, skipped


def score(agent, prompts, mode, split):
    qs = questions()
    records = []
    for prompt in prompts:
        started = time.perf_counter()
        out = agent.predict(prompt['prompt'], qs, mode=mode)
        elapsed = (time.perf_counter() - started) * 1000
        answers = out['answers']
        records.append({
            'status': 'scored', 'prompt_id': prompt['prompt_id'], 'split': split, 'probe': PROBE,
            'version': '1', 'question_version': QUESTION_VERSION, 'probability_event': EVENT,
            'mode': mode, 'readout': {t: answers[f'{t}_success'].get('readout') for t in TIERS},
            'calibrated': {t: answers[f'{t}_success'].get('calibrated') for t in TIERS},
            'probabilities': {t: answers[f'{t}_success']['noul'] for t in TIERS},
            'decision_model': 'vega-0.8b', 'decision_duration_ms': elapsed,
            'usage': out.get('usage', {})})
    return records


def write_exclusive(path, records):
    with Path(path).open('x') as stream:
        for record in records:
            stream.write(json.dumps(record, sort_keys=True) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--rescore', type=Path,
                        default=Path('evidence/day8/medium-validation-code-mbpp401-rescore-20261120.json'))
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True)
    parser.add_argument('--engine-output', type=Path, required=True)
    parser.add_argument('--fitted-output', type=Path, required=True)
    parser.add_argument('--policy-dir', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--device', default='mps')
    parser.add_argument('--max-train', type=int)
    parser.add_argument('--max-validation', type=int)
    args = parser.parse_args(argv)
    for path in (args.engine_output, args.fitted_output, args.policy_dir):
        if not path.resolve().is_relative_to(Path('runs').resolve()):
            parser.error('private outputs must be under runs/')
        if path.exists():
            parser.error(f'output already exists: {path}')
    if args.report.exists():
        parser.error(f'report already exists: {args.report}')
    # Reserve the prediction files before any model work.
    for path in (args.engine_output, args.fitted_output):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.open('x').close()

    manifest = read_jsonl(args.manifest)
    if any(row['split'] not in {'train', 'validation', 'test'} for row in manifest):
        raise ValueError('unexpected split in manifest')
    train = [row for row in manifest if row['split'] == 'train'][:args.max_train]
    validation = [row for row in manifest if row['split'] == 'validation'][:args.max_validation]
    rescore = json.loads(args.rescore.read_text())
    if rescore['source_prompt_id'] != 'mbpp:401' or rescore['corrected_classification']['outcome'] != 'incorrect':
        raise ValueError('unexpected MBPP reclassification evidence')
    train_outcomes = load_outcomes(args.train_results, 'train')
    rows, skipped = train_rows(train, train_outcomes)

    import laya
    import torch
    import transformers
    import vegaml
    timings = {}
    started = time.perf_counter()
    agent = laya.Agent(vegaml=True, device=args.device)
    timings['load_s'] = time.perf_counter() - started

    args.engine_output.unlink()
    started = time.perf_counter()
    write_exclusive(args.engine_output, score(agent, validation, 'engine', 'validation'))
    timings['engine_validation_s'] = time.perf_counter() - started

    started = time.perf_counter()
    fit_report = agent.fit([{'state': r['state'], 'gold': r['gold']} for r in rows], questions=questions())
    timings['fit_s'] = time.perf_counter() - started
    agent.save_calibration(str(args.policy_dir))

    args.fitted_output.unlink()
    started = time.perf_counter()
    write_exclusive(args.fitted_output, score(agent, validation, 'ttt', 'validation'))
    timings['fitted_validation_s'] = time.perf_counter() - started

    report = {
        'run_id': 'laya-vega-fit-20261130',
        'packages': {'laya': laya.__version__, 'vegaml': getattr(vegaml, '__version__', None),
                     'torch': torch.__version__, 'transformers': transformers.__version__,
                     'python': platform.python_version()},
        'device': str(agent.device), 'reader': 'Qwen/Qwen3.5-0.8B (vegaml default)',
        'agent': repr(agent), 'context_tokens': agent.context_tokens,
        'questions': questions(), 'question_version': QUESTION_VERSION,
        'train_rows': len(rows), 'train_skipped': skipped,
        'train_label_rates': {f'{t}_success': sum(r['gold'][f'{t}_success'] for r in rows) / len(rows)
                              for t in TIERS},
        'validation_prompts': len(validation),
        'fit_report': fit_report, 'thresholds': agent.thresholds(),
        'timings_s': timings,
        'outputs': {'engine': str(args.engine_output), 'fitted': str(args.fitted_output),
                    'policy_dir': str(args.policy_dir)},
        'input_sha256': {str(p): sha256(p) for p in (args.manifest, args.rescore,
                                                    *args.train_results, *args.validation_results)},
        'limits': ['Labels are saved train outcomes only; validation is scored, never fitted; the test split is unused.',
                   'No generation request was made.',
                   'vegaml marks MPS as experimental; results are for this Mac and the 0.8B reader only.'],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as stream:
        stream.write(json.dumps(report, indent=2, default=str) + '\n')
    print(json.dumps({'report': str(args.report), 'timings_s': timings,
                      'serving': fit_report.get('serving'), 'kept': fit_report.get('kept')}))


if __name__ == '__main__':
    main()
