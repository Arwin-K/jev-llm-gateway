"""Pick keep-local thresholds on train out-of-fold predictions; measure what they do on validation.

For each router and kept-accuracy target, the threshold is the lowest score whose train
out-of-fold kept accuracy still meets the target (largest train coverage). It is then applied
unchanged to validation predictions, reporting realized coverage and kept accuracy per tier. A
two-stage cascade is also evaluated: keep on small if P(small) >= t_small, else keep on medium if
P(medium) >= t_medium, else escalate to the user's frontier model. Validation never moves a
threshold. Frontier answers are not measured, so escalation share is the frontier-spend proxy.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import CLASSIFIED, TIERS, load_outcomes, read_jsonl, sha256  # noqa: E402
from risk_coverage import coverage_at_accuracy  # noqa: E402


def probs(path, split):
    rows = [r for r in read_jsonl(path) if r.get('status') == 'scored']
    if any(r['split'] != split for r in rows) or len({r['prompt_id'] for r in rows}) != len(rows):
        raise ValueError(f'{path}: expected unique {split} records')
    return {r['prompt_id']: r['probabilities'] for r in rows}


def realized(pred, outcomes, tier, threshold):
    ids = [p for p in pred if outcomes[tier].get(p) in CLASSIFIED]
    kept = [p for p in ids if threshold is not None and pred[p][tier] >= threshold]
    correct = sum(outcomes[tier][p] == 'correct' for p in kept)
    return {'n': len(ids), 'kept': len(kept), 'coverage': len(kept) / len(ids),
            'kept_accuracy': correct / len(kept) if kept else None}


def cascade(pred, outcomes, t_small, t_medium):
    ids = [p for p in pred if all(outcomes[t].get(p) in CLASSIFIED for t in TIERS)]
    route = {}
    for p in ids:
        if t_small is not None and pred[p]['small'] >= t_small:
            route[p] = 'small'
        elif t_medium is not None and pred[p]['medium'] >= t_medium:
            route[p] = 'medium'
        else:
            route[p] = 'frontier'
    out = {'n': len(ids)}
    for tier in ('small', 'medium', 'frontier'):
        members = [p for p in ids if route[p] == tier]
        out[tier] = {'share': len(members) / len(ids), 'count': len(members)}
        if tier != 'frontier':
            out[tier]['kept_accuracy'] = (sum(outcomes[tier][p] == 'correct' for p in members) / len(members)
                                          if members else None)
    local = [p for p in ids if route[p] != 'frontier']
    out['local_share'] = len(local) / len(ids)
    out['local_kept_accuracy'] = (sum(outcomes[route[p]][p] == 'correct' for p in local) / len(local)
                                  if local else None)
    # Reference points for the same validation prompts.
    out['always_medium_accuracy'] = sum(outcomes['medium'][p] == 'correct' for p in ids) / len(ids)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--router', action='append', required=True, help='NAME=TRAIN_OOF_PATH,VALIDATION_PATH')
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True)
    parser.add_argument('--rescore', type=Path,
                        default=Path('evidence/day8/medium-validation-code-mbpp401-rescore-20261120.json'))
    parser.add_argument('--targets', type=float, nargs='+', default=[0.90, 0.95])
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')
    rescore = json.loads(args.rescore.read_text())
    if rescore['source_prompt_id'] != 'mbpp:401' or rescore['corrected_classification']['outcome'] != 'incorrect':
        raise ValueError('unexpected MBPP reclassification evidence')
    train_out = load_outcomes(args.train_results, 'train')
    val_out = load_outcomes(args.validation_results, 'validation',
                            [{'prompt_id': 'mbpp:401', 'tier': 'medium', 'outcome': 'incorrect'}])
    report = {'run_id': args.run_id, 'threshold_source': 'train out-of-fold predictions only',
              'targets': args.targets, 'routers': {}, 'input_sha256': {}}
    for item in args.router:
        name, _, paths = item.partition('=')
        train_path, val_path = (Path(p) for p in paths.split(','))
        report['input_sha256'].update({str(train_path): sha256(train_path), str(val_path): sha256(val_path)})
        tr, va = probs(train_path, 'train'), probs(val_path, 'validation')
        entry = {}
        for target in args.targets:
            thresholds, per_tier = {}, {}
            for tier in TIERS:
                ids = [p for p in tr if train_out[tier].get(p) in CLASSIFIED]
                pick = coverage_at_accuracy([tr[p][tier] for p in ids],
                                            [train_out[tier][p] == 'correct' for p in ids], target)
                thresholds[tier] = pick['threshold']
                per_tier[tier] = {'threshold': pick['threshold'], 'train_oof_coverage': pick['coverage'],
                                  'train_oof_kept_accuracy': pick['kept_accuracy'],
                                  'validation': realized(va, val_out, tier, pick['threshold'])}
            entry[f'{target:.2f}'] = {'per_tier': per_tier,
                                      'cascade_validation': cascade(va, val_out, thresholds['small'], thresholds['medium'])}
        report['routers'][name] = entry
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    for name, entry in report['routers'].items():
        for target, e in entry.items():
            m, c = e['per_tier']['medium'], e['cascade_validation']
            print(f'{name:22s} target {target}: keep-on-medium train cov {m["train_oof_coverage"]:.3f} -> '
                  f'validation cov {m["validation"]["coverage"]:.3f} acc {m["validation"]["kept_accuracy"] or 0:.3f} | '
                  f'cascade small {c["small"]["share"]:.3f} medium {c["medium"]["share"]:.3f} '
                  f'frontier {c["frontier"]["share"]:.3f} local acc {c["local_kept_accuracy"] or 0:.3f}')


if __name__ == '__main__':
    main()
