"""Package a trained DistilBERT success classifier as a CLI router artifact.

Reads the training run's model directory, its sweep report (temperatures and settings), and its
calibrated out-of-fold train predictions. Keep thresholds are recomputed from train only: for
each kept-accuracy target and tier, the lowest score whose out-of-fold kept accuracy still meets
the target. The backend model each tier was trained on is taken from the train result records,
so the CLI can refuse a router trained for different models. Writes `router.json` and `model/`.
Validation figures from a threshold-transfer report are copied as provenance only.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import CLASSIFIED, TIERS, load_outcomes, read_jsonl, sha256  # noqa: E402
from risk_coverage import coverage_at_accuracy  # noqa: E402

KIND = 'keep-or-escalate-success-classifier'


def backend_models(paths):
    models = {}
    for path in paths:
        for row in read_jsonl(path):
            if row.get('split') == 'train' and row.get('tier') in TIERS and row.get('model'):
                models.setdefault(row['tier'], set()).add(row['model'])
    if set(models) != set(TIERS) or any(len(v) != 1 for v in models.values()):
        raise ValueError(f'expected exactly one backend model per tier in train results, got {models}')
    return {t: next(iter(v)) for t, v in models.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--sweep-report', type=Path, required=True)
    parser.add_argument('--oof', type=Path, required=True)
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--transfer-report', type=Path, help='optional validation provenance')
    parser.add_argument('--transfer-router-name', default='distilbert')
    parser.add_argument('--targets', type=float, nargs='+', default=[0.90, 0.95])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')

    sweep = json.loads(args.sweep_report.read_text())
    outcomes = load_outcomes(args.train_results, 'train')
    oof = {r['prompt_id']: r['probabilities'] for r in read_jsonl(args.oof) if r['split'] == 'train'}
    thresholds, train_coverage = {}, {}
    for target in args.targets:
        key = f'{target:.2f}'
        thresholds[key], train_coverage[key] = {}, {}
        for tier in TIERS:
            ids = [p for p in oof if outcomes[tier].get(p) in CLASSIFIED]
            pick = coverage_at_accuracy([oof[p][tier] for p in ids], [outcomes[tier][p] == 'correct' for p in ids],
                                        target)
            thresholds[key][tier] = pick['threshold']
            train_coverage[key][tier] = {'coverage': pick['coverage'], 'kept_accuracy': pick['kept_accuracy']}
    validation = None
    if args.transfer_report:
        transfer = json.loads(args.transfer_report.read_text())['routers'][args.transfer_router_name]
        for key in thresholds:
            for tier in TIERS:
                recorded = transfer[key]['per_tier'][tier]['threshold']
                if recorded != thresholds[key][tier]:
                    raise ValueError(f'threshold mismatch with transfer report at {key}/{tier}: '
                                     f'{recorded} != {thresholds[key][tier]}')
        validation = {key: {'keep_on_medium': transfer[key]['per_tier']['medium']['validation'],
                            'cascade': transfer[key]['cascade_validation']} for key in thresholds}

    manifest = {
        'artifact_kind': KIND, 'format_version': 1, 'run_id': sweep['run_id'],
        'base_model': sweep['base_model'], 'base_revision': sweep['base_revision'],
        'max_length': sweep['max_length'], 'tiers': list(TIERS),
        'backend_models': backend_models(args.train_results),
        'temperatures': sweep['selected']['temperatures'],
        'thresholds': thresholds,
        'threshold_rule': 'train out-of-fold: lowest score whose kept accuracy meets the target (largest coverage)',
        'train_oof_coverage': train_coverage,
        'validation_provenance': validation,
        'label': 'P(tier answer externally scores correct); parse errors count as incorrect',
        'selection': {'rule': sweep['selection_rule'], 'lr': sweep['selected']['lr'],
                      'epochs': sweep['selected']['epochs']},
        'inputs_sha256': {str(p): sha256(p) for p in (args.sweep_report, args.oof, *args.train_results)},
        'notes': ['Retrain for other backend models; the CLI refuses a router whose trained-for models differ.',
                  'Held-out test performance is not included until the frozen router is evaluated once.'],
    }
    args.output.mkdir(parents=True)
    shutil.copytree(args.model_dir, args.output / 'model')
    (args.output / 'router.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'artifact': str(args.output), 'backend_models': manifest['backend_models'],
                      'thresholds': thresholds}, indent=2))


if __name__ == '__main__':
    main()
