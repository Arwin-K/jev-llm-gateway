"""Audit native Laya tier-choice decisions against saved small/medium outcomes.

The router runs made no generation requests. This script joins each saved decision to
independently scored answers already on disk, reports what the policy would have
achieved, and measures whether Laya's medium-tier probability ranks prompts that the
small tier fails ahead of prompts it answers correctly. It reports no prompt or answer
text and selects no operating point.
"""
import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

CLASSIFIED = {'correct', 'incorrect', 'parse_error'}
TIERS = ('small', 'medium')


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)] if ordered else None


def auc(scores, positives):
    """Mann-Whitney AUC with tie credit; None when either class is empty."""
    pos = [s for s, y in zip(scores, positives) if y]
    neg = [s for s, y in zip(scores, positives) if not y]
    if not pos or not neg:
        return None
    ranked = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(ranked):
        j = i
        while j + 1 < len(ranked) and scores[ranked[j + 1]] == scores[ranked[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[ranked[k]] = (i + j) / 2 + 1
        i = j + 1
    pos_rank_sum = sum(r for r, y in zip(ranks, positives) if y)
    return (pos_rank_sum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def bootstrap_auc(scores, positives, groups, *, repetitions, seed):
    by_group = defaultdict(list)
    for index, group in enumerate(groups):
        by_group[group].append(index)
    keys = sorted(by_group)
    rng = random.Random(seed)
    values = []
    for _ in range(repetitions):
        picked = [i for _ in keys for i in by_group[keys[rng.randrange(len(keys))]]]
        value = auc([scores[i] for i in picked], [positives[i] for i in picked])
        if value is not None:
            values.append(value)
    values.sort()
    return {'repetitions': repetitions, 'seed': seed, 'valid_repetitions': len(values),
            'ci95': [percentile(values, .025), percentile(values, .975)] if values else None}


def usage_totals(rows):
    # Counter addition drops zero totals; keep observed zero output tokens visible.
    totals = {}
    for row in rows:
        for key, value in row.get('usage', {}).items():
            totals[key] = totals.get(key, 0) + value
    return totals


def load_outcomes(paths, split, overrides=()):
    """Return {tier: {prompt_id: outcome}}; later files and overrides replace earlier rows."""
    outcomes = {tier: {} for tier in TIERS}
    for path in paths:
        for row in read_jsonl(path):
            if row.get('split') == split and row.get('tier') in outcomes:
                outcomes[row['tier']][row['prompt_id']] = row['outcome']
    for override in overrides:
        if override['prompt_id'] not in outcomes[override['tier']]:
            raise ValueError(f"override target {override['prompt_id']}/{override['tier']} absent")
        outcomes[override['tier']][override['prompt_id']] = override['outcome']
    return outcomes


def summarize(decisions_path, split, index, outcomes, prompt_chars=None, *,
              repetitions=2000, seed=29):
    rows = read_jsonl(decisions_path)
    ids = [row['prompt_id'] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError(f'duplicate prompt ID in {decisions_path}')
    if any(pid not in index or index[pid]['split'] != split for pid in ids):
        raise ValueError(f'decisions in {decisions_path} do not match {split} split')
    if any(row.get('status') == 'selected' and row['selection']['policy'] != 'laya-choice'
           for row in rows):
        raise ValueError(f'non-laya-choice decision in {decisions_path}')

    selected = [row for row in rows if row['status'] == 'selected']
    tiers = Counter(row['selection']['tier'] for row in selected)
    by_task = Counter(f"{index[row['prompt_id']]['task']}/{row['selection']['tier']}" for row in selected)
    errors = Counter(f"{row.get('error_category')}/{row.get('cause_category')}"
                     for row in rows if row['status'] != 'selected')
    # The first decision includes checkpoint load on this host; report it separately.
    latencies = [row['selection']['decision_duration_ms'] for row in selected]
    p_medium = {row['prompt_id']: row['probabilities']['medium'] for row in selected}

    def policy(choose):
        counts = Counter()
        for pid in p_medium:
            counts[outcomes[choose(pid)].get(pid, 'missing_saved_result')] += 1
        return dict(counts)

    joined = [pid for pid in p_medium
              if outcomes['small'].get(pid) in CLASSIFIED and outcomes['medium'].get(pid) in CLASSIFIED]
    excluded = Counter(f"small={outcomes['small'].get(pid, 'missing')},medium={outcomes['medium'].get(pid, 'missing')}"
                       for pid in p_medium if pid not in set(joined))

    def discrimination(pids, score_of):
        scores = [score_of(pid) for pid in pids]
        groups = [index[pid]['group_id'] for pid in pids]
        events = {
            'small_not_correct': [outcomes['small'][pid] != 'correct' for pid in pids],
            'medium_correct_where_small_not': [outcomes['small'][pid] != 'correct' and
                                               outcomes['medium'][pid] == 'correct' for pid in pids],
        }
        out = {}
        for name, positives in events.items():
            out[name] = {'n': len(pids), 'positives': sum(positives), 'auc': auc(scores, positives)}
            if repetitions and out[name]['auc'] is not None:
                out[name]['bootstrap'] = bootstrap_auc(scores, positives, groups,
                                                       repetitions=repetitions, seed=seed)
        return out

    tasks = sorted({index[pid]['task'] for pid in joined})
    laya_disc = {'all': discrimination(joined, p_medium.get)}
    laya_disc |= {task: discrimination([p for p in joined if index[p]['task'] == task], p_medium.get)
                  for task in tasks}
    report = {
        'split': split,
        'attempted': len(rows), 'selected': len(selected), 'errors': dict(errors),
        'selected_tiers': dict(tiers), 'selected_by_task': dict(sorted(by_task.items())),
        'p_medium': {'min': min(p_medium.values()), 'median': percentile(list(p_medium.values()), .5),
                     'max': max(p_medium.values()),
                     'by_task_median': {task: percentile([p_medium[p] for p in p_medium
                                                          if index[p]['task'] == task], .5)
                                        for task in sorted({index[p]['task'] for p in p_medium})}},
        'decision_duration_ms': {'first': latencies[0] if latencies else None,
                                 'n_after_first': len(latencies[1:]),
                                 'median_after_first': percentile(latencies[1:], .5),
                                 'p95_after_first': percentile(latencies[1:], .95)},
        'usage_totals': usage_totals(selected),
        'saved_outcomes_if_routed': {
            'laya_choice': policy({row['prompt_id']: row['selection']['tier'] for row in selected}.get),
            'always_small': policy(lambda pid: 'small'),
            'always_medium': policy(lambda pid: 'medium'),
        },
        'discrimination_population': {'joined_both_tiers_classified': len(joined),
                                      'excluded': dict(excluded)},
        'laya_p_medium_discrimination': laya_disc,
    }
    if prompt_chars is not None:
        report['prompt_length_comparator_discrimination'] = {
            'all': discrimination(joined, prompt_chars.get)} | {
            task: discrimination([p for p in joined if index[p]['task'] == task], prompt_chars.get)
            for task in tasks}
    return report


def share_sweep(decisions_path, outcomes, shares=(.1, .2, .3, .4, .5, .6, .7, .8, .9)):
    """Descriptive: route the top-q share by P(medium) to medium versus a same-share random mix."""
    rows = [row for row in read_jsonl(decisions_path) if row['status'] == 'selected']
    pids = [row['prompt_id'] for row in rows
            if outcomes['small'].get(row['prompt_id']) in CLASSIFIED and
            outcomes['medium'].get(row['prompt_id']) in CLASSIFIED]
    p = {row['prompt_id']: row['probabilities']['medium'] for row in rows}
    ordered = sorted(pids, key=lambda pid: (-p[pid], pid))
    small_correct = sum(outcomes['small'][pid] == 'correct' for pid in pids)
    medium_correct = sum(outcomes['medium'][pid] == 'correct' for pid in pids)
    out = []
    for share in shares:
        k = round(share * len(pids))
        top = set(ordered[:k])
        correct = sum(outcomes['medium' if pid in top else 'small'][pid] == 'correct' for pid in pids)
        random_expected = (k * medium_correct + (len(pids) - k) * small_correct) / len(pids)
        out.append({'medium_share': k / len(pids), 'medium_routed': k, 'correct': correct,
                    'same_share_random_expected_correct': round(random_expected, 2),
                    'difference': round(correct - random_expected, 2)})
    return {'n': len(pids), 'always_small_correct': small_correct,
            'always_medium_correct': medium_correct, 'rows': out,
            'note': 'Descriptive ranking check on saved outcomes; no threshold or operating point is selected.'}


def build(args):
    index = {row['prompt_id']: row for row in read_jsonl(args.index)}
    manifest = {row['prompt_id']: len(row['prompt']) for row in read_jsonl(args.manifest)}
    rescore = json.loads(Path(args.rescore).read_text())
    if rescore['source_prompt_id'] != 'mbpp:401' or \
            rescore['corrected_classification']['outcome'] != 'incorrect':
        raise ValueError('unexpected MBPP reclassification evidence')
    override = [{'prompt_id': 'mbpp:401', 'tier': 'medium', 'outcome': 'incorrect'}]
    validation_outcomes = load_outcomes(args.validation_results, 'validation', override)
    train_outcomes = load_outcomes(args.train_results, 'train')
    inputs = [args.index, args.manifest, args.rescore, args.validation_decisions,
              args.train_decisions, args.pilot_decisions, *args.validation_results, *args.train_results]
    return {
        'run_id': 'laya-choice-routing-audit-20261129',
        'router': {'policy': 'laya-choice', 'version': '2', 'question_version': 'laya-routing-choice-v2',
                   'decision_model': 'typed-decisions', 'laya_package': '0.5.2',
                   'eligible_tiers': list(TIERS)},
        'train_pilot': summarize(args.pilot_decisions, 'train', index, train_outcomes, repetitions=0),
        'train': summarize(args.train_decisions, 'train', index, train_outcomes, manifest,
                           repetitions=args.repetitions),
        'validation': summarize(args.validation_decisions, 'validation', index, validation_outcomes,
                                manifest, repetitions=args.repetitions),
        'validation_share_sweep': share_sweep(args.validation_decisions, validation_outcomes),
        'classification_override': override[0] | {'source': str(args.rescore)},
        'input_sha256': {str(path): sha256(path) for path in inputs},
        'limits': [
            'Laya made routing decisions only; every outcome is a saved, independently scored local answer.',
            'Probabilities are for the event "Laya routing choice among eligible tiers", not answer correctness, so no calibration metric is reported for them.',
            'AUC measures whether P(medium) ranks small-tier failures first; prompt length is a naive comparator, not a proposed router.',
            'The share sweep is descriptive and selects no threshold; provider/capacity costs are unknown, so no cost-quality claim is made.',
            'Frontier is ineligible and absent; this is not a three-tier, DistilBERT, or held-out test result.',
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=Path('docs/day2-manifest-index.jsonl'))
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--rescore', type=Path,
                        default=Path('evidence/day8/medium-validation-code-mbpp401-rescore-20261120.json'))
    parser.add_argument('--pilot-decisions', type=Path, required=True)
    parser.add_argument('--train-decisions', type=Path, required=True)
    parser.add_argument('--validation-decisions', type=Path, required=True)
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True)
    parser.add_argument('--repetitions', type=int, default=2000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'output': str(args.output)}))


if __name__ == '__main__':
    main()
