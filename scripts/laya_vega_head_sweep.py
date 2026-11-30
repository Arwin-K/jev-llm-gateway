"""Tune and fit Laya vega heads on cached reader features; select on train only, score validation once.

Runs in `.venv-laya-vega` (needs numpy + vegaml). Reads the feature cache written by
`laya_vega_features.py`, so no model is loaded. For each success question it:
1. builds group-aware 5-fold splits of the train rows;
2. scores every (PCA k, L2) setting out of fold using vegaml's own `TTTHead`;
3. picks the setting by the pre-registered rule (docs/DECISIONS.md, 2026-11-30): lowest
   out-of-fold AURC, the keep-on-cheaper-model risk–coverage area (``--selection log_loss`` reproduces
   the first sweep), then fits one temperature on those out-of-fold predictions;
4. refits the chosen head on all train rows and scores validation once.
vegaml's default (k=128, l2=0.01) is scored the same way as a reference. Validation never
influences selection; the held-out test split is never read. Records use the success-probe
shape so `laya_success_probe_audit.py` can audit them.
"""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import (CLASSIFIED, EVENT, PROBE, QUESTION_VERSION, TIERS,  # noqa: E402
                                      load_outcomes, read_jsonl, sha256)
from risk_coverage import aurc  # noqa: E402

DEFAULT_K = (8, 16, 32, 64, 128, 256)
# vegaml's head uses plain gradient descent with lr=1.0; L2 >= 10 diverged on 2026-11-30, so the
# default grid stops at 1.0 and any non-finite fit is rejected rather than scored.
DEFAULT_L2 = (0.001, 0.01, 0.1, 1.0)
REFERENCE = (128, 0.01)  # vegaml TTTHead defaults used by laya.Agent.fit


def fold_of(group_id, folds):
    """Deterministic group-aware fold: every prompt of a group lands in the same fold."""
    return int(hashlib.sha256(group_id.encode()).hexdigest(), 16) % folds


def log_loss(probs, labels):
    eps = 1e-7
    return -sum(math.log(min(1 - eps, max(eps, p))) if y else math.log(min(1 - eps, max(eps, 1 - p)))
                for p, y in zip(probs, labels)) / len(labels)


def to_logit(p):
    p = min(1 - 1e-7, max(1e-7, p))
    return math.log(p / (1 - p))


def fit_temperature(probs, labels, grid=None):
    """Single temperature minimising log loss of sigmoid(logit / T); grid search, deterministic."""
    grid = grid or [math.exp(x / 40) for x in range(-80, 161)]  # ~0.135 .. ~55
    logits = [to_logit(p) for p in probs]
    best = min(grid, key=lambda t: log_loss([1 / (1 + math.exp(-z / t)) for z in logits], labels))
    return best


def apply_temperature(probs, t):
    return [1 / (1 + math.exp(-to_logit(p) / t)) for p in probs]


def batch_true_probability(head, X):
    """Vectorised TTTHead.predict for the 'true' label (same arithmetic as vegaml.ttt)."""
    import numpy as np
    Z = (np.asarray(X, dtype=np.float32) - head.mu) / head.sd
    Zp = ((Z - head.c) @ head.P) / head.s
    logits = Zp @ head.W + head.b
    logits = logits - logits.max(1, keepdims=True)
    e = np.exp(logits)
    p = e / e.sum(1, keepdims=True)
    return p[:, head.labels.index('true')].astype(float).tolist()


def finite_head(head):
    import numpy as np
    return bool(np.isfinite(head.W).all() and np.isfinite(head.b).all())


def oof_predictions(head_cls, X, y, folds_of_rows, k, l2, folds):
    """Out-of-fold P(true), or None when any fold's fit diverged (non-finite weights)."""
    out = [None] * len(y)
    labels = ['true' if v else 'false' for v in y]
    for f in range(folds):
        train = [i for i, g in enumerate(folds_of_rows) if g != f]
        test = [i for i, g in enumerate(folds_of_rows) if g == f]
        head = head_cls(['false', 'true'], k=k, l2=l2).fit(X[train], [labels[i] for i in train])
        if not finite_head(head):
            return None
        for i, p in zip(test, batch_true_probability(head, X[test])):
            out[i] = p
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--features', type=Path, required=True)
    parser.add_argument('--index', type=Path, default=Path('docs/day2-manifest-index.jsonl'))
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--folds', type=int, default=5)
    parser.add_argument('--k', type=int, nargs='+', default=list(DEFAULT_K))
    parser.add_argument('--l2', type=float, nargs='+', default=list(DEFAULT_L2))
    parser.add_argument('--tuned-output', type=Path, required=True)
    parser.add_argument('--reference-output', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--oof-output', type=Path,
                        help='optional runs/ file: calibrated out-of-fold train predictions of the tuned heads')
    parser.add_argument('--selection', choices=('aurc', 'log_loss'), default='aurc',
                        help='out-of-fold selection metric; aurc is the pre-registered rule')
    args = parser.parse_args(argv)
    for path in (args.tuned_output, args.reference_output):
        if not path.resolve().is_relative_to(Path('runs').resolve()):
            parser.error('private prediction records must be under runs/')
    for path in (args.tuned_output, args.reference_output, args.report):
        if path.exists():
            parser.error(f'output already exists: {path}')

    import numpy as np
    from vegaml.ttt import TTTHead

    data = np.load(args.features)
    index = {row['prompt_id']: row for row in read_jsonl(args.index)}
    train_ids = [str(x) for x in data['train__prompt_ids']]
    val_ids = [str(x) for x in data['validation__prompt_ids']]
    if any(index[p]['split'] != 'train' for p in train_ids) or any(index[p]['split'] != 'validation' for p in val_ids):
        raise ValueError('feature cache split mismatch')
    outcomes = load_outcomes(args.train_results, 'train')
    keep = [i for i, p in enumerate(train_ids) if all(outcomes[t].get(p) in CLASSIFIED for t in TIERS)]
    rows_folds = [fold_of(index[train_ids[i]]['group_id'], args.folds) for i in keep]

    started = time.perf_counter()
    selection, val_probs, oof_probs = {}, {'tuned': {}, 'reference': {}}, {}
    for tier in TIERS:
        qid = f'{tier}_success'
        X = data[f'train__{qid}'][keep]
        y = [outcomes[tier][train_ids[i]] == 'correct' for i in keep]
        grid = []
        for k in args.k:
            for l2 in args.l2:
                with np.errstate(over='ignore', invalid='ignore'):
                    oof = oof_predictions(TTTHead, X, y, rows_folds, k, l2, args.folds)
                grid.append({'k': k, 'l2': l2, 'diverged': oof is None,
                             'oof_log_loss': None if oof is None else log_loss(oof, y),
                             'oof_aurc': None if oof is None else aurc(oof, y), '_oof': oof})
                print(f'{time.strftime("%H:%M:%S")} {qid} k={k} l2={l2} '
                      f'oof_log_loss={"diverged" if oof is None else round(grid[-1]["oof_log_loss"], 4)}', flush=True)
        base_rate = sum(y) / len(y)
        valid = [r for r in grid if not r['diverged']]
        if not valid:
            raise RuntimeError(f'every head setting diverged for {qid}')
        metric = 'oof_aurc' if args.selection == 'aurc' else 'oof_log_loss'
        # Ties go to the simpler head: fewer PCA components, then stronger L2.
        best = min(valid, key=lambda r: (r[metric], r['k'], -r['l2']))
        ref = next((r for r in grid if (r['k'], r['l2']) == REFERENCE), None)
        if ref is None or ref['diverged']:
            raise RuntimeError('the vegaml reference head (k=128, l2=0.01) must be in the grid and converge')
        chosen = {}
        for name, row in (('tuned', best), ('reference', ref)):
            t = fit_temperature(row['_oof'], y)
            calibrated = apply_temperature(row['_oof'], t)
            if name == 'tuned':
                oof_probs[tier] = calibrated
            head = TTTHead(['false', 'true'], k=row['k'], l2=row['l2']).fit(
                X, ['true' if v else 'false' for v in y])
            if not finite_head(head):
                raise RuntimeError(f'final {name} head diverged for {qid}')
            val_probs[name][tier] = apply_temperature(batch_true_probability(head, data[f'validation__{qid}']), t)
            chosen[name] = {'k': row['k'], 'l2': row['l2'], 'temperature': t,
                            'oof_aurc': row['oof_aurc'],
                            'oof_log_loss_raw': row['oof_log_loss'],
                            'oof_log_loss_calibrated': log_loss(calibrated, y)}
        selection[qid] = {'train_rows': len(y), 'train_success_rate': base_rate,
                          'constant_base_rate_log_loss': log_loss([base_rate] * len(y), y),
                          'grid': [{k: v for k, v in r.items() if k != '_oof'} for r in grid],
                          **chosen}

    for name, path in (('tuned', args.tuned_output), ('reference', args.reference_output)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x') as stream:
            for i, pid in enumerate(val_ids):
                stream.write(json.dumps({
                    'status': 'scored', 'prompt_id': pid, 'split': 'validation', 'probe': PROBE, 'version': '1',
                    'question_version': QUESTION_VERSION, 'probability_event': EVENT,
                    'mode': f'cached-head-{name}', 'probabilities': {t: val_probs[name][t][i] for t in TIERS},
                    'head': {t: {k: selection[f'{t}_success'][name][k] for k in ('k', 'l2', 'temperature')}
                             for t in TIERS},
                    'decision_model': 'vega-0.8b', 'decision_duration_ms': 0.0,
                    'usage': {}}, sort_keys=True) + '\n')

    if args.oof_output:
        if not args.oof_output.resolve().is_relative_to(Path('runs').resolve()):
            raise SystemExit('out-of-fold predictions must be under runs/')
        with args.oof_output.open('x') as stream:
            for j, i in enumerate(keep):
                stream.write(json.dumps({
                    'status': 'scored', 'prompt_id': train_ids[i], 'split': 'train', 'probe': PROBE,
                    'version': '1', 'question_version': QUESTION_VERSION, 'probability_event': EVENT,
                    'mode': 'cached-head-tuned-oof', 'probabilities': {t: oof_probs[t][j] for t in TIERS},
                    'decision_model': 'vega-0.8b', 'decision_duration_ms': 0.0, 'usage': {}}, sort_keys=True) + '\n')
    report = {'run_id': args.run_id, 'features': str(args.features), 'features_sha256': sha256(args.features),
              'folds': args.folds, 'fold_rule': 'sha256(group_id) mod folds', 'selection_metric':
              f'out-of-fold {args.selection} on train (ties: smaller k, larger l2); '
              'temperature fit on the same out-of-fold predictions',
              'reference': {'k': REFERENCE[0], 'l2': REFERENCE[1]}, 'questions': selection,
              'outputs': {'tuned': str(args.tuned_output), 'reference': str(args.reference_output)},
              'train_results_sha256': {str(p): sha256(p) for p in args.train_results},
              'elapsed_s': time.perf_counter() - started,
              'limits': ['Selection and calibration use train only; validation is scored once per head.',
                         'decision_duration_ms is 0 because features were cached; serving cost is the feature pass '
                         '(~0.15-0.25 s per question on this Mac).']}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'report': str(args.report), 'chosen': {q: {n: s[n] for n in ('tuned', 'reference')}
                                                             for q, s in selection.items()}}, indent=1), flush=True)


if __name__ == '__main__':
    main()
