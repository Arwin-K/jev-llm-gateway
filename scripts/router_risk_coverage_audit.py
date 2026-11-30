"""Compare routers on the pre-registered keep-on-a-cheaper-model risk–coverage metric (stdlib only).

Each `--prediction NAME=PATH` is a validation file in the success-probe shape: one record per
prompt with `probabilities` = {tier: P(that tier's answer is correct)}. For each tier and router
this reports AURC (lower is better), AURC skill (0 = random ordering, 1 = perfect), and the
largest coverage, i.e. share of prompts kept off the more expensive model, at kept accuracy
>= 90% and >= 95%. It adds a seeded group bootstrap and the naive prompt-length comparator.
Thresholds here are read off validation, so coverage-at-accuracy is descriptive. A deployable
threshold must be fixed from train or validation before the held-out test.
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import CLASSIFIED, TIERS, load_outcomes, read_jsonl, sha256  # noqa: E402
from risk_coverage import aurc, summary  # noqa: E402


def bootstrap(scores, correct, groups, *, reps, seed):
    by = {}
    for i, g in enumerate(groups):
        by.setdefault(g, []).append(i)
    keys = sorted(by)
    rng = random.Random(seed)
    values = []
    for _ in range(reps):
        idx = [i for _ in keys for i in by[keys[rng.randrange(len(keys))]]]
        values.append(aurc([scores[i] for i in idx], [correct[i] for i in idx]))
    values.sort()
    return [values[int(.025 * (reps - 1))], values[int(.975 * (reps - 1))]]


def evaluate(scores_by_id, outcomes, index, tier, *, reps, seed):
    ids = [p for p in sorted(scores_by_id) if outcomes[tier].get(p) in CLASSIFIED]
    scores = [scores_by_id[p] for p in ids]
    correct = [outcomes[tier][p] == 'correct' for p in ids]
    out = summary(scores, correct)
    if reps:
        out['aurc_ci95'] = bootstrap(scores, correct, [index[p]['group_id'] for p in ids], reps=reps, seed=seed)
    out['by_task'] = {}
    for task in sorted({index[p]['task'] for p in ids}):
        sub = [i for i, p in enumerate(ids) if index[p]['task'] == task]
        out['by_task'][task] = summary([scores[i] for i in sub], [correct[i] for i in sub])
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prediction', action='append', required=True, help='NAME=PATH')
    parser.add_argument('--index', type=Path, default=Path('docs/day2-manifest-index.jsonl'))
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--rescore', type=Path,
                        default=Path('evidence/day8/medium-validation-code-mbpp401-rescore-20261120.json'))
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True)
    parser.add_argument('--reps', type=int, default=2000)
    parser.add_argument('--seed', type=int, default=41)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')
    index = {r['prompt_id']: r for r in read_jsonl(args.index)}
    rescore = json.loads(args.rescore.read_text())
    if rescore['source_prompt_id'] != 'mbpp:401' or rescore['corrected_classification']['outcome'] != 'incorrect':
        raise ValueError('unexpected MBPP reclassification evidence')
    outcomes = load_outcomes(args.validation_results, 'validation',
                             [{'prompt_id': 'mbpp:401', 'tier': 'medium', 'outcome': 'incorrect'}])
    val_ids = {p for p, r in index.items() if r['split'] == 'validation'}

    routers, inputs = {}, [args.index, args.rescore, *args.validation_results]
    for item in args.prediction:
        name, _, path = item.partition('=')
        path = Path(path)
        rows = [r for r in read_jsonl(path) if r.get('status') == 'scored']
        ids = [r['prompt_id'] for r in rows]
        if len(ids) != len(set(ids)) or set(ids) != val_ids:
            raise ValueError(f'{name}: expected one scored record for each of the {len(val_ids)} validation prompts')
        routers[name] = {t: {r['prompt_id']: r['probabilities'][t] for r in rows} for t in TIERS}
        inputs.append(path)
    # Naive comparator: shorter prompts are assumed easier (score = -characters).
    chars = {r['prompt_id']: len(r['prompt']) for r in read_jsonl(args.manifest) if r['prompt_id'] in val_ids}
    routers['prompt_length_comparator'] = {t: {p: -c for p, c in chars.items()} for t in TIERS}

    report = {'run_id': args.run_id, 'split': 'validation', 'metric': 'keep-on-cheaper-model risk–coverage',
              'definitions': {'coverage': 'share of prompts kept on this tier (not escalated)',
                              'risk': 'error rate (incorrect or parse error) among kept prompts',
                              'aurc_skill': '(random AURC - AURC) / (random AURC - oracle AURC)'},
              'tiers': {t: {name: evaluate(scores[t], outcomes, index, t, reps=args.reps, seed=args.seed)
                            for name, scores in routers.items()} for t in TIERS},
              'input_sha256': {str(p): sha256(p) for p in inputs},
              'limits': ['Coverage-at-accuracy thresholds are read off validation and are descriptive only.',
                         'Escalated prompts are assumed to go to the user\'s frontier model, whose answers are not measured here.']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    for tier in TIERS:
        print(f'== keep on {tier} (overall accuracy {report["tiers"][tier]["prompt_length_comparator"]["overall_accuracy"]:.3f})')
        for name, r in report['tiers'][tier].items():
            c90, c95 = r['coverage_at_accuracy']['0.90'], r['coverage_at_accuracy']['0.95']
            ci = r.get('aurc_ci95')
            print(f'  {name:34s} AURC {r["aurc"]:.4f}' + (f' [{ci[0]:.4f},{ci[1]:.4f}]' if ci else '') +
                  f' skill {r["aurc_skill"]:+.3f}  cov@90% {c90["coverage"]:.3f}  cov@95% {c95["coverage"]:.3f}')


if __name__ == '__main__':
    main()
