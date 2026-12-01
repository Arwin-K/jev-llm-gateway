"""Compare router artifacts on benchmark and everyday validation prompts, exactly as the CLI routes them.

Each artifact is loaded through the CLI's own scorer (calibrated P(correct) per local tier) and its
stored thresholds, and every validation prompt is routed with the CLI's cascade (frontier treated as
enabled, so "escalate" is visible). The script reports per domain (benchmark; everyday, also by
source): per-tier AURC, and at each kept-accuracy target the share of prompts kept on small, on
medium, and escalated, plus kept accuracy against a random router with the same shares.
It also routes a fixed list of probe prompts and flags any that appear in a training manifest.
Validation only: the test split is never read.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import CLASSIFIED, TIERS, load_outcomes, read_jsonl  # noqa: E402
from risk_coverage import aurc  # noqa: E402

PROBES = ['hello', 'thanks!', 'hey, how are you?', 'What is the capital of France?', 'what is 12 + 30?',
          "Translate 'see you tomorrow' into French.", 'Write a haiku about rain.',
          'Suggest three names for a coffee shop.', 'Summarize the plot of Romeo and Juliet in two sentences.',
          'Explain quantum entanglement to a physics graduate, with the relevant equations.',
          'Write a Python function that merges overlapping intervals, with tests.',
          'Prove that there are infinitely many primes of the form 4k+3.',
          'Prove the twin prime conjecture.']


def route(probs, thresholds):
    """The CLI cascade with frontier enabled: cheapest tier whose probability clears its threshold."""
    for tier in TIERS:
        th = thresholds.get(tier)
        if th is not None and probs[tier] >= th:
            return tier
    return 'frontier'


def summarize(ids, probs, outcomes, thresholds_by_target):
    ok = {t: {i: outcomes[t][i] == 'correct' for i in ids} for t in TIERS}
    n = len(ids)
    out = {'prompts': n, 'base_accuracy': {t: sum(ok[t].values()) / n for t in TIERS},
           'aurc': {t: aurc([probs[i][t] for i in ids], [ok[t][i] for i in ids]) for t in TIERS}}
    out['mean_aurc'] = sum(out['aurc'].values()) / len(TIERS)
    out['targets'] = {}
    for target, th in thresholds_by_target.items():
        routes = {i: route(probs[i], th) for i in ids}
        count = {t: sum(r == t for r in routes.values()) for t in (*TIERS, 'frontier')}
        kept = [i for i in ids if routes[i] != 'frontier']
        correct = sum(ok[routes[i]][i] for i in kept)
        random_correct = sum(count[t] * out['base_accuracy'][t] for t in TIERS)
        out['targets'][target] = {
            'share': {t: c / n for t, c in count.items()},
            'kept_accuracy': correct / len(kept) if kept else None,
            'random_same_shares_kept_accuracy': random_correct / len(kept) if kept else None,
            'small_kept_accuracy': (sum(ok['small'][i] for i in kept if routes[i] == 'small') / count['small']
                                    if count['small'] else None)}
    return out


def evaluate(rows, probs, outcomes, thresholds_by_target):
    usable = [r for r in rows if all(outcomes[t].get(r['prompt_id']) in CLASSIFIED for t in TIERS)]
    domains = {'benchmark': [r for r in usable if r.get('task') != 'everyday'],
               'everyday': [r for r in usable if r.get('task') == 'everyday']}
    for source in sorted({r['source'] for r in domains['everyday']}):
        domains[f'everyday/{source}'] = [r for r in domains['everyday'] if r['source'] == source]
    return {name: summarize([r['prompt_id'] for r in rs], probs, outcomes, thresholds_by_target)
            for name, rs in domains.items() if rs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifests', type=Path, nargs='+', required=True)
    parser.add_argument('--validation-results', type=Path, nargs='+', required=True,
                        help='benchmark validation results and everyday label files')
    parser.add_argument('--router', nargs='+', required=True, metavar='NAME=ARTIFACT_DIR')
    parser.add_argument('--device', default='mps')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')
    from laya_gateway.routing.success_router import DistilBertSuccessScorer, load_manifest

    manifest = [r for path in args.manifests for r in read_jsonl(path)]
    validation = [r for r in manifest if r['split'] == 'validation']
    training_text = {r['prompt'].strip().lower() for r in manifest if r['split'] == 'train'}
    outcomes = load_outcomes(args.validation_results, 'validation')
    report = {'validation_results': [str(p) for p in args.validation_results],
              'manifests': [str(p) for p in args.manifests], 'routers': {}, 'probes': {}}
    for spec in args.router:
        name, _, path = spec.partition('=')
        art = load_manifest(Path(path))
        scorer = DistilBertSuccessScorer(art, args.device)
        probs = {r['prompt_id']: scorer.score(r['prompt']) for r in validation}
        report['routers'][name] = {'artifact': path, 'run_id': art.run_id, 'thresholds': art.thresholds,
                                   'domains': evaluate(validation, probs, outcomes, art.thresholds)}
        for text in PROBES:
            p = scorer.score(text)
            report['probes'].setdefault(text, {'in_training_set': text.strip().lower() in training_text})[name] = {
                'probabilities': p, 'route': {t: route(p, th) for t, th in art.thresholds.items()}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')

    for name, rep in report['routers'].items():
        print(f'\n== {name} ({rep["run_id"]})')
        for domain, d in rep['domains'].items():
            line = f'{domain:18} n={d["prompts"]:4} AURC s/m {d["aurc"]["small"]:.3f}/{d["aurc"]["medium"]:.3f}'
            for target, t in d['targets'].items():
                s = t['share']
                acc = f'{t["kept_accuracy"]:.3f} (random {t["random_same_shares_kept_accuracy"]:.3f})' if t['kept_accuracy'] is not None else '-'
                line += f' | {target}: small {s["small"]:.0%} medium {s["medium"]:.0%} escalate {s["frontier"]:.0%} kept acc {acc}'
            print(line)
    print('\nprobe routes at 0.90:')
    for text, per in report['probes'].items():
        cells = '  '.join(f'{n}: {v["route"].get("0.90", "?"):8} P={v["probabilities"]["small"]:.2f}/{v["probabilities"]["medium"]:.2f}'
                          for n, v in per.items() if n != 'in_training_set')
        print(f'  {text[:48]:48} {cells}{"  (in train)" if per["in_training_set"] else ""}')


if __name__ == '__main__':
    main()
