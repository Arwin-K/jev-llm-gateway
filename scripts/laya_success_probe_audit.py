"""Audit Laya per-tier success probabilities against saved small/medium outcomes.

The probe made no generation requests and chose no tier. For each tier this reports
calibration of P(answer externally scores correct) (Brier, ECE, and a constant base-rate
Brier for reference), discrimination (AUC with a seeded group bootstrap), whether Laya
orders the two tiers the way observed accuracy does, and a descriptive small-share sweep
for the laya-threshold rule "use small when P(small) clears a threshold, else medium".
No threshold is selected: local capacity costs are unknown.
"""
import argparse
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from laya_gateway.routing.calibration import BinaryObservation, binary_report

_choice_path = Path(__file__).resolve().parent / 'laya_choice_routing_audit.py'
_spec = spec_from_file_location('laya_choice_routing_audit', _choice_path)
choice_audit = module_from_spec(_spec)
_spec.loader.exec_module(choice_audit)
auc, bootstrap_auc, load_outcomes = choice_audit.auc, choice_audit.bootstrap_auc, choice_audit.load_outcomes
percentile, read_jsonl, sha256 = choice_audit.percentile, choice_audit.read_jsonl, choice_audit.sha256
usage_totals = choice_audit.usage_totals

CLASSIFIED = choice_audit.CLASSIFIED
TIERS = ('small', 'medium')
EVENT = 'specified generator answer externally scores correct'


def _discrimination(pids, scores, positives, index, repetitions, seed):
    value = auc(scores, positives)
    out = {'n': len(pids), 'positives': sum(positives), 'auc': value}
    if repetitions and value is not None:
        out['bootstrap'] = bootstrap_auc(scores, positives, [index[p]['group_id'] for p in pids],
                                         repetitions=repetitions, seed=seed)
    return out


def summarize(probe_path, split, index, outcomes, prompt_chars=None, *, repetitions=2000, seed=31,
              probe='laya-success-probe', question_version='laya-generator-success-v1'):
    rows = read_jsonl(probe_path)
    ids = [row['prompt_id'] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError(f'duplicate prompt ID in {probe_path}')
    if any(pid not in index or index[pid]['split'] != split for pid in ids):
        raise ValueError(f'probe records in {probe_path} do not match {split} split')
    if any(row.get('probe') != probe or row.get('question_version') != question_version for row in rows):
        raise ValueError(f'unexpected probe identity in {probe_path}')
    scored = [row for row in rows if row['status'] == 'scored']
    if any(row['probability_event'] != EVENT for row in scored):
        raise ValueError('probe probability event mismatch')
    errors = {}
    for row in rows:
        if row['status'] != 'scored':
            key = f"{row['error_category']}: {row.get('error_message')}"
            errors[key] = errors.get(key, 0) + 1
    p = {row['prompt_id']: row['probabilities'] for row in scored}
    latencies = [row['decision_duration_ms'] for row in scored]
    tasks = sorted({index[pid]['task'] for pid in p})

    per_tier = {}
    for tier in TIERS:
        pids = [pid for pid in p if outcomes[tier].get(pid) in CLASSIFIED]
        occurred = [outcomes[tier][pid] == 'correct' for pid in pids]
        samples = [BinaryObservation(p[pid][tier], hit, EVENT) for pid, hit in zip(pids, occurred)]
        calibration = binary_report(samples, expected=len(p))
        base_rate = sum(occurred) / len(occurred)
        calibration['observed_success_rate'] = base_rate
        calibration['mean_probability'] = sum(p[pid][tier] for pid in pids) / len(pids)
        calibration['constant_base_rate_brier'] = sum((base_rate - hit) ** 2 for hit in occurred) / len(occurred)
        disc = {'all': _discrimination(pids, [p[x][tier] for x in pids], occurred, index, repetitions, seed)}
        for task in tasks:
            sub = [x for x in pids if index[x]['task'] == task]
            disc[task] = _discrimination(sub, [p[x][tier] for x in sub],
                                         [outcomes[tier][x] == 'correct' for x in sub], index, repetitions, seed)
        entry = {'probability': {'min': min(p[x][tier] for x in pids), 'median': percentile([p[x][tier] for x in pids], .5),
                                 'max': max(p[x][tier] for x in pids)},
                 'calibration': calibration, 'success_discrimination': disc}
        if prompt_chars is not None:
            # Shorter prompts are the naive "likely success" score, so negate length.
            entry['prompt_length_comparator_auc'] = auc([-prompt_chars[x] for x in pids], occurred)
        per_tier[tier] = entry

    both = [pid for pid in p if all(outcomes[t].get(pid) in CLASSIFIED for t in TIERS)]
    return {
        'split': split, 'attempted': len(rows), 'scored': len(scored), 'errors': errors,
        'decision_duration_ms': {'first': latencies[0] if latencies else None,
                                 'median_after_first': percentile(latencies[1:], .5),
                                 'p95_after_first': percentile(latencies[1:], .95)},
        'usage_totals': usage_totals(scored),
        'per_tier': per_tier,
        'tier_ordering': {
            'joined_both_tiers_classified': len(both),
            'laya_rates_medium_above_small': sum(p[x]['medium'] > p[x]['small'] for x in both),
            'laya_rates_small_above_medium': sum(p[x]['small'] > p[x]['medium'] for x in both),
            'observed_small_correct': sum(outcomes['small'][x] == 'correct' for x in both),
            'observed_medium_correct': sum(outcomes['medium'][x] == 'correct' for x in both),
            'auc_small_minus_medium_probability_for_small_correct_and_medium_not': auc(
                [p[x]['small'] - p[x]['medium'] for x in both],
                [outcomes['small'][x] == 'correct' and outcomes['medium'][x] != 'correct' for x in both]),
        },
    }


def small_share_sweep(probe_path, outcomes, shares=(.1, .2, .3, .4, .5, .6, .7, .8, .9)):
    """Descriptive: small for the top-q share by P(small success), medium otherwise."""
    rows = [row for row in read_jsonl(probe_path) if row['status'] == 'scored']
    p = {row['prompt_id']: row['probabilities']['small'] for row in rows}
    pids = [pid for pid in p if all(outcomes[t].get(pid) in CLASSIFIED for t in TIERS)]
    ordered = sorted(pids, key=lambda pid: (-p[pid], pid))
    small_correct = sum(outcomes['small'][x] == 'correct' for x in pids)
    medium_correct = sum(outcomes['medium'][x] == 'correct' for x in pids)
    out = []
    for share in shares:
        k = round(share * len(pids))
        top = set(ordered[:k])
        correct = sum(outcomes['small' if x in top else 'medium'][x] == 'correct' for x in pids)
        random_expected = (k * small_correct + (len(pids) - k) * medium_correct) / len(pids)
        out.append({'small_share': k / len(pids), 'small_routed': k,
                    'threshold_equivalent': p[ordered[k - 1]] if k else None,
                    'correct': correct, 'same_share_random_expected_correct': round(random_expected, 2),
                    'difference': round(correct - random_expected, 2)})
    return {'n': len(pids), 'always_small_correct': small_correct, 'always_medium_correct': medium_correct,
            'rows': out, 'note': 'Descriptive; no threshold is selected because local capacity costs are unknown.'}


def build(args):
    index = {row['prompt_id']: row for row in read_jsonl(args.index)}
    chars = {row['prompt_id']: len(row['prompt']) for row in read_jsonl(args.manifest)}
    rescore = json.loads(Path(args.rescore).read_text())
    if rescore['source_prompt_id'] != 'mbpp:401' or \
            rescore['corrected_classification']['outcome'] != 'incorrect':
        raise ValueError('unexpected MBPP reclassification evidence')
    override = [{'prompt_id': 'mbpp:401', 'tier': 'medium', 'outcome': 'incorrect'}]
    validation_outcomes = load_outcomes(args.validation_results, 'validation', override)
    train_outcomes = load_outcomes(args.train_results, 'train') if args.train_results else None
    identity = {'probe': args.probe_name, 'question_version': args.question_version}
    inputs = [args.index, args.manifest, args.rescore, args.validation_probe, *args.validation_results]
    report = {
        'run_id': args.run_id,
        'probe': {'name': args.probe_name, 'question_version': args.question_version,
                  'probability_event': EVENT, 'eligible_tiers': list(TIERS)},
    }
    if args.pilot_probe:
        report['train_pilot'] = summarize(args.pilot_probe, 'train', index, train_outcomes,
                                          repetitions=0, **identity)
        inputs.append(args.pilot_probe)
    if args.train_probe:
        report['train'] = summarize(args.train_probe, 'train', index, train_outcomes, chars,
                                    repetitions=args.repetitions, **identity)
        inputs.append(args.train_probe)
    if args.train_probe or args.pilot_probe:
        inputs.extend(args.train_results)
    report |= {
        'validation': summarize(args.validation_probe, 'validation', index, validation_outcomes, chars,
                                repetitions=args.repetitions, **identity),
        'validation_small_share_sweep': small_share_sweep(args.validation_probe, validation_outcomes),
        'classification_override': override[0] | {'source': str(args.rescore)},
        'input_sha256': {str(path): sha256(path) for path in inputs},
        'limits': [
            'The decision model answered success questions only; every outcome is a saved, independently scored local answer.',
            'Calibration uses equal-width 10-bin ECE and Brier on the defined success event; parse errors count as not correct.',
            'The small-share sweep is descriptive; no operating point is selected because local capacity costs are unknown.',
            'Frontier is ineligible and absent; this is not a three-tier, DistilBERT, or held-out test result.',
        ],
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=Path('docs/day2-manifest-index.jsonl'))
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--rescore', type=Path,
                        default=Path('evidence/day8/medium-validation-code-mbpp401-rescore-20261120.json'))
    parser.add_argument('--run-id', default='laya-success-probe-audit-20261129')
    parser.add_argument('--probe-name', default='laya-success-probe')
    parser.add_argument('--question-version', default='laya-generator-success-v1')
    parser.add_argument('--pilot-probe', type=Path)
    parser.add_argument('--train-probe', type=Path)
    parser.add_argument('--validation-probe', type=Path, required=True)
    parser.add_argument('--train-results', type=Path, nargs='+', default=[])
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True)
    parser.add_argument('--repetitions', type=int, default=2000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if (args.pilot_probe or args.train_probe) and not args.train_results:
        parser.error('train probes need --train-results')
    report = build(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'output': str(args.output)}))


if __name__ == '__main__':
    main()
