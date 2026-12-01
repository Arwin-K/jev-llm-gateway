"""Fine-tune DistilBERT success classifiers for keep-on-a-cheaper-model routing (open, local, free).

Runs in `.venv-distilbert` (locked `training` extra) with HF_HUB_OFFLINE=1 after
`scripts/fetch_distilbert_model.sh`. One DistilBERT model with two sigmoid outputs predicts
P(small answer correct) and P(medium answer correct) from the prompt text alone.

Pre-registered rule (docs/DECISIONS.md, 2026-11-30): learning rate and epoch count are chosen by
group-aware 5-fold out-of-fold AURC on train only (the mean over both tiers, because one model
serves both). Ties go to fewer epochs, then the lower learning rate. One temperature per tier is
fit on the selected out-of-fold predictions. The chosen setting is retrained on all train rows
and validation is scored once. The held-out test split is never read.
"""
import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import CLASSIFIED, TIERS, load_outcomes, read_jsonl, sha256  # noqa: E402
from laya_vega_head_sweep import apply_temperature, fit_temperature, fold_of, log_loss  # noqa: E402
from risk_coverage import aurc  # noqa: E402

BASE_MODEL = 'distilbert/distilbert-base-uncased'
BASE_REVISION = '12040accade4e8a0f71eabdb258fecc2e7e948be'
PROBE = 'distilbert-success'
QUESTION_VERSION = 'distilbert-success-v1'
EVENT = 'specified generator answer externally scores correct'


def set_seed(seed):
    import numpy as np
    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def encode(tokenizer, texts, max_length):
    return tokenizer(texts, truncation=True, max_length=max_length, padding='max_length', return_tensors='pt')


def predict(model, enc, device, batch_size=32):
    import torch
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, enc['input_ids'].shape[0], batch_size):
            batch = {k: v[i:i + batch_size].to(device) for k, v in enc.items()}
            out.append(torch.sigmoid(model(**batch).logits).float().cpu())
    return torch.cat(out).tolist()


def train_eval(texts, labels, eval_texts, *, tokenizer, device, lr, epochs, max_length, batch_size, seed,
               eval_epochs=()):
    """Train one model; return {epoch: eval probabilities} for each epoch in eval_epochs, and the model."""
    import torch
    from transformers import AutoModelForSequenceClassification
    set_seed(seed)
    model = AutoModelForSequenceClassification.from_pretrained(
        BASE_MODEL, revision=BASE_REVISION, num_labels=len(TIERS),
        problem_type='multi_label_classification').to(device)
    enc = encode(tokenizer, texts, max_length)
    y = torch.tensor(labels, dtype=torch.float32)
    eval_enc = encode(tokenizer, eval_texts, max_length) if eval_texts else None
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    steps = epochs * ((len(texts) + batch_size - 1) // batch_size)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: max(0.0, 1 - s / steps))
    rng = random.Random(seed)
    results = {}
    for epoch in range(1, epochs + 1):
        model.train()
        order = list(range(len(texts)))
        rng.shuffle(order)
        for i in range(0, len(order), batch_size):
            idx = order[i:i + batch_size]
            batch = {k: v[idx].to(device) for k, v in enc.items()}
            loss = torch.nn.functional.binary_cross_entropy_with_logits(model(**batch).logits, y[idx].to(device))
            loss.backward()
            opt.step()
            sched.step()
            opt.zero_grad()
        if epoch in eval_epochs and eval_enc is not None:
            results[epoch] = predict(model, eval_enc, device)
    return results, model


def records(ids, probs, split, mode):
    for pid, p in zip(ids, probs):
        yield {'status': 'scored', 'prompt_id': pid, 'split': split, 'probe': PROBE, 'version': '1',
               'question_version': QUESTION_VERSION, 'probability_event': EVENT, 'mode': mode,
               'probabilities': {t: p[i] for i, t in enumerate(TIERS)},
               'decision_model': f'{BASE_MODEL}@{BASE_REVISION[:12]}', 'decision_duration_ms': 0.0, 'usage': {}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, nargs='+', default=[Path('runs/day2-manifest.jsonl')],
                        help='one or more prompt manifests (e.g. benchmark + everyday); prompt ids must be unique')
    parser.add_argument('--train-results', type=Path, nargs='+', required=True)
    parser.add_argument('--lr', type=float, nargs='+', default=[2e-5, 5e-5])
    parser.add_argument('--epochs', type=int, nargs='+', default=[2, 3, 4])
    parser.add_argument('--folds', type=int, default=5)
    parser.add_argument('--max-length', type=int, default=256)
    parser.add_argument('--batch-size', type=int, default=16)
    parser.add_argument('--seed', type=int, default=17)
    parser.add_argument('--device', default='mps')
    parser.add_argument('--max-train', type=int, help='smoke tests only')
    parser.add_argument('--max-validation', type=int, help='smoke tests only')
    parser.add_argument('--validation-output', type=Path, required=True)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--oof-output', type=Path, help='optional runs/ file: calibrated out-of-fold train predictions')
    args = parser.parse_args(argv)
    for path in (args.validation_output, args.model_dir):
        if not path.resolve().is_relative_to(Path('runs').resolve()):
            parser.error('private outputs must be under runs/')
    for path in (args.validation_output, args.model_dir, args.report):
        if path.exists():
            parser.error(f'output already exists: {path}')
    args.validation_output.parent.mkdir(parents=True, exist_ok=True)
    args.validation_output.open('x').close()  # reserve before any training

    import torch
    import transformers
    from transformers import AutoTokenizer
    manifest = [r for path in args.manifest for r in read_jsonl(path)]
    if len({r['prompt_id'] for r in manifest}) != len(manifest):
        parser.error('prompt ids repeat across manifests')
    outcomes = load_outcomes(args.train_results, 'train')
    train = [r for r in manifest if r['split'] == 'train'
             and all(outcomes[t].get(r['prompt_id']) in CLASSIFIED for t in TIERS)][:args.max_train]
    validation = [r for r in manifest if r['split'] == 'validation'][:args.max_validation]
    labels = [[float(outcomes[t][r['prompt_id']] == 'correct') for t in TIERS] for r in train]
    folds = [fold_of(r['group_id'], args.folds) for r in train]
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, revision=BASE_REVISION)
    device = args.device
    started = time.perf_counter()

    grid = {(lr, e): [None] * len(train) for lr in args.lr for e in args.epochs}
    for lr in args.lr:
        for f in range(args.folds):
            tr = [i for i, g in enumerate(folds) if g != f]
            te = [i for i, g in enumerate(folds) if g == f]
            preds, model = train_eval([train[i]['prompt'] for i in tr], [labels[i] for i in tr],
                                      [train[i]['prompt'] for i in te], tokenizer=tokenizer, device=device,
                                      lr=lr, epochs=max(args.epochs), max_length=args.max_length,
                                      batch_size=args.batch_size, seed=args.seed + f, eval_epochs=set(args.epochs))
            del model
            for e, p in preds.items():
                for i, row in zip(te, p):
                    grid[(lr, e)][i] = row
            print(f'{time.strftime("%H:%M:%S")} lr={lr} fold {f + 1}/{args.folds} done '
                  f'elapsed {time.perf_counter() - started:.0f}s', flush=True)

    table = []
    for (lr, e), oof in grid.items():
        per_tier = {t: {'oof_aurc': aurc([p[i] for p in oof], [y[i] == 1.0 for y in labels]),
                        'oof_log_loss': log_loss([p[i] for p in oof], [y[i] == 1.0 for y in labels])}
                    for i, t in enumerate(TIERS)}
        table.append({'lr': lr, 'epochs': e, 'mean_oof_aurc': sum(v['oof_aurc'] for v in per_tier.values()) / len(TIERS),
                      'per_tier': per_tier})
    best = min(table, key=lambda r: (r['mean_oof_aurc'], r['epochs'], r['lr']))
    oof = grid[(best['lr'], best['epochs'])]
    temperatures = {t: fit_temperature([p[i] for p in oof], [y[i] == 1.0 for y in labels]) for i, t in enumerate(TIERS)}
    print(f'selected lr={best["lr"]} epochs={best["epochs"]} temperatures={temperatures}', flush=True)

    final_start = time.perf_counter()
    preds, model = train_eval([r['prompt'] for r in train], labels, [r['prompt'] for r in validation],
                              tokenizer=tokenizer, device=device, lr=best['lr'], epochs=best['epochs'],
                              max_length=args.max_length, batch_size=args.batch_size, seed=args.seed,
                              eval_epochs={best['epochs']})
    final_s = time.perf_counter() - final_start
    raw = preds[best['epochs']]
    calibrated = [[apply_temperature([p[i]], temperatures[t])[0] for i, t in enumerate(TIERS)] for p in raw]
    model.save_pretrained(args.model_dir)
    tokenizer.save_pretrained(args.model_dir)

    # Serving cost: single-prompt latency on this device after warm-up.
    one = encode(tokenizer, [validation[0]['prompt']], args.max_length)
    for _ in range(3):
        predict(model, one, device)
    timings = []
    for row in validation[:50]:
        t0 = time.perf_counter()
        predict(model, encode(tokenizer, [row['prompt']], args.max_length), device)
        timings.append((time.perf_counter() - t0) * 1000)
    timings.sort()

    if args.oof_output:
        if not args.oof_output.resolve().is_relative_to(Path('runs').resolve()):
            raise SystemExit('out-of-fold predictions must be under runs/')
        oof_cal = [[apply_temperature([p[i]], temperatures[t])[0] for i, t in enumerate(TIERS)] for p in oof]
        with args.oof_output.open('x') as stream:
            for rec in records([r['prompt_id'] for r in train], oof_cal, 'train', 'selected-oof'):
                stream.write(json.dumps(rec, sort_keys=True) + '\n')
    args.validation_output.unlink()
    with args.validation_output.open('x') as stream:
        for rec in records([r['prompt_id'] for r in validation], calibrated, 'validation', 'selected'):
            stream.write(json.dumps(rec, sort_keys=True) + '\n')
    report = {'run_id': args.run_id, 'base_model': BASE_MODEL, 'base_revision': BASE_REVISION,
              'packages': {'torch': torch.__version__, 'transformers': transformers.__version__},
              'device': device, 'max_length': args.max_length, 'batch_size': args.batch_size, 'seed': args.seed,
              'train_rows': len(train), 'validation_prompts': len(validation), 'folds': args.folds,
              'train_rows_by_task': dict(Counter(r.get('task', '?') for r in train)),
              'validation_prompts_by_task': dict(Counter(r.get('task', '?') for r in validation)),
              'fold_rule': 'sha256(group_id) mod folds (same as the vega sweep)',
              'selection_rule': 'min mean out-of-fold AURC over tiers; ties: fewer epochs, lower lr',
              'grid': table, 'selected': {'lr': best['lr'], 'epochs': best['epochs'], 'temperatures': temperatures},
              'timings_s': {'cv_and_selection': final_start - started, 'final_fit_and_validation': final_s},
              'serving_latency_ms_batch1': {'n': len(timings), 'median': timings[len(timings) // 2],
                                            'p95': timings[int(.95 * (len(timings) - 1))]},
              'outputs': {'validation': str(args.validation_output), 'model_dir': str(args.model_dir)},
              'input_sha256': {str(p): sha256(p) for p in (*args.manifest, *args.train_results)},
              'limits': ['Selection and temperatures use train only; validation is scored once.',
                         'Inputs are prompt text only; no task metadata.',
                         f'Prompts are truncated to {args.max_length} DistilBERT tokens.']}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'report': str(args.report), 'selected': report['selected'],
                      'timings_s': report['timings_s'], 'latency': report['serving_latency_ms_batch1']}), flush=True)


if __name__ == '__main__':
    main()
