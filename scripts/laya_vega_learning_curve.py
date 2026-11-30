"""Learning curve for Laya vega heads: does more labelled train data still improve routing?

Runs in `.venv-laya-vega` on the cached features (no model is loaded). For each train fraction
it draws group-aware random subsamples (several seeds; the full set once), refits both success
heads with the settings already selected by the pre-registered out-of-fold AURC sweep, and scores
validation. This is a diagnostic: nothing is selected from it, and the held-out test is not read.
AURC and coverage-at-accuracy do not depend on temperature, so heads are scored uncalibrated.
Every fit appends one JSON line to --progress-log (and stdout) so the run can be watched live.
"""
import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import CLASSIFIED, TIERS, load_outcomes, read_jsonl, sha256  # noqa: E402
from laya_vega_head_sweep import batch_true_probability, finite_head  # noqa: E402
from risk_coverage import aurc, coverage_at_accuracy, oracle_aurc  # noqa: E402


def subsample(rows, groups, fraction, seed):
    """Group-aware: draw whole groups until the requested share of rows is reached."""
    if fraction >= 1:
        return list(range(len(rows)))
    by = {}
    for i, g in enumerate(groups):
        by.setdefault(g, []).append(i)
    keys = sorted(by)
    random.Random(seed).shuffle(keys)
    target, picked = round(fraction * len(rows)), []
    for g in keys:
        if len(picked) >= target:
            break
        picked.extend(by[g])
    return sorted(picked)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--features', type=Path, required=True)
    parser.add_argument('--sweep-report', type=Path, required=True, help='AURC sweep report with selected k/l2')
    parser.add_argument('--index', type=Path, default=Path('docs/day2-manifest-index.jsonl'))
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True)
    parser.add_argument('--fractions', type=float, nargs='+', default=[0.1, 0.25, 0.5, 0.75, 1.0])
    parser.add_argument('--seeds', type=int, default=10)
    parser.add_argument('--progress-log', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args(argv)
    for path in (args.progress_log, args.output):
        if path.exists():
            parser.error(f'output already exists: {path}')

    import numpy as np
    from vegaml.ttt import TTTHead

    sweep = json.loads(args.sweep_report.read_text())
    settings = {t: (sweep['questions'][f'{t}_success']['tuned']['k'], sweep['questions'][f'{t}_success']['tuned']['l2'])
                for t in TIERS}
    data = np.load(args.features)
    index = {r['prompt_id']: r for r in read_jsonl(args.index)}
    train_ids = [str(x) for x in data['train__prompt_ids']]
    val_ids = [str(x) for x in data['validation__prompt_ids']]
    tr_out = load_outcomes(args.train_results, 'train')
    va_out = load_outcomes(args.validation_results, 'validation',
                           [{'prompt_id': 'mbpp:401', 'tier': 'medium', 'outcome': 'incorrect'}])
    keep = [i for i, p in enumerate(train_ids) if all(tr_out[t].get(p) in CLASSIFIED for t in TIERS)]
    groups = [index[train_ids[i]]['group_id'] for i in keep]
    val_keep = {t: [j for j, p in enumerate(val_ids) if va_out[t].get(p) in CLASSIFIED] for t in TIERS}
    val_correct = {t: [va_out[t][val_ids[j]] == 'correct' for j in val_keep[t]] for t in TIERS}
    ceiling = {t: {'oracle_aurc': oracle_aurc(val_correct[t]),
                   'oracle_coverage_at_0.95': coverage_at_accuracy(
                       [1.0 if c else 0.0 for c in val_correct[t]], val_correct[t], .95)['coverage']} for t in TIERS}
    # A perfect router keeps every correct prompt plus enough errors to sit exactly at 95%.
    for t in TIERS:
        n_ok, n = sum(val_correct[t]), len(val_correct[t])
        ceiling[t]['max_coverage_at_0.95'] = min(1.0, n_ok / 0.95 / n)

    args.progress_log.parent.mkdir(parents=True, exist_ok=True)
    log = args.progress_log.open('x')
    started, fits = time.perf_counter(), []
    plan = [(f, s) for f in args.fractions for s in (range(args.seeds) if f < 1 else [0])]
    for n_done, (fraction, seed) in enumerate(plan, 1):
        rows = subsample(keep, groups, fraction, seed)
        result = {'fraction': fraction, 'seed': seed, 'train_rows': len(rows)}
        for tier in TIERS:
            k, l2 = settings[tier]
            X = data[f'train__{tier}_success'][[keep[i] for i in rows]]
            y = ['true' if tr_out[tier][train_ids[keep[i]]] == 'correct' else 'false' for i in rows]
            with np.errstate(over='ignore', invalid='ignore'):
                head = TTTHead(['false', 'true'], k=k, l2=l2).fit(X, y)
            if not finite_head(head):
                result[tier] = {'diverged': True}
                continue
            p = batch_true_probability(head, data[f'validation__{tier}_success'][val_keep[tier]])
            result[tier] = {'aurc': aurc(p, val_correct[tier]),
                            'coverage_at_0.90': coverage_at_accuracy(p, val_correct[tier], .90)['coverage'],
                            'coverage_at_0.95': coverage_at_accuracy(p, val_correct[tier], .95)['coverage']}
        result['elapsed_s'] = round(time.perf_counter() - started, 1)
        result['progress'] = f'{n_done}/{len(plan)}'
        fits.append(result)
        line = json.dumps(result)
        log.write(line + '\n')
        log.flush()
        print(line, flush=True)
    log.close()

    summary = {}
    for fraction in args.fractions:
        group = [f for f in fits if f['fraction'] == fraction]
        summary[str(fraction)] = {'fits': len(group), 'train_rows_mean': statistics.mean(f['train_rows'] for f in group)}
        for tier in TIERS:
            for metric in ('aurc', 'coverage_at_0.90', 'coverage_at_0.95'):
                values = [f[tier][metric] for f in group if metric in f[tier]]
                summary[str(fraction)][f'{tier}_{metric}'] = {
                    'mean': statistics.mean(values), 'sd': statistics.pstdev(values) if len(values) > 1 else 0.0,
                    'min': min(values), 'max': max(values)}
    report = {'run_id': args.run_id, 'settings': {t: {'k': k, 'l2': l2} for t, (k, l2) in settings.items()},
              'fractions': args.fractions, 'seeds_per_fraction': args.seeds, 'validation_ceiling': ceiling,
              'summary': summary, 'fits': fits, 'elapsed_s': time.perf_counter() - started,
              'inputs_sha256': {str(p): sha256(p) for p in (args.features, args.sweep_report, *args.train_results,
                                                              *args.validation_results)},
              'limits': ['Diagnostic only: nothing is selected from validation here; the test split is not read.',
                         'Coverage-at-accuracy uses validation thresholds and is descriptive.',
                         'Head settings are fixed at the full-data selection; smaller subsets might prefer others.']}
    with args.output.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'done': True, 'output': str(args.output), 'elapsed_s': round(report['elapsed_s'], 1)}), flush=True)


if __name__ == '__main__':
    main()
