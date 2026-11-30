"""Cache Laya vega reader features for train and validation prompts (run once, reuse for fits).

Runs in `.venv-laya-vega` with HF_HUB_OFFLINE=1. For each prompt and each success question it
stores exactly what `Vega.fit` reads: `vega.features(prompt_text, question)` from the frozen
reader, with questions converted the way `laya.Agent.fit` converts them. Later head fits and
hyperparameter sweeps then take seconds instead of a ~20 minute fit. The held-out test split is
never read. Output is private (under runs/) because it is derived from benchmark prompts.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from laya_vega_fit_experiment import QUESTION_VERSION, questions, read_jsonl, sha256  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--output', type=Path, required=True, help='.npz under runs/')
    parser.add_argument('--device', default='mps')
    parser.add_argument('--splits', nargs='+', default=['train', 'validation'], choices=['train', 'validation'])
    parser.add_argument('--max-per-split', type=int)
    parser.add_argument('--progress-every', type=int, default=50)
    args = parser.parse_args(argv)
    if not args.output.resolve().is_relative_to(Path('runs').resolve()) or args.output.suffix != '.npz':
        parser.error('output must be a .npz under runs/')
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.open('x').close()  # reserve before model work

    import numpy as np
    import laya
    import vegaml
    from laya.vega import _to_vega_questions

    manifest = read_jsonl(args.manifest)
    agent = laya.Agent(vegaml=True, device=args.device)
    vq = _to_vega_questions(questions())
    arrays, meta = {}, {'question_version': QUESTION_VERSION, 'questions': questions(),
                        'packages': {'laya': laya.__version__, 'vegaml': getattr(vegaml, '__version__', None)},
                        'device': str(agent.device), 'manifest_sha256': sha256(args.manifest), 'splits': {}}
    started = time.perf_counter()
    try:
        for split in args.splits:
            prompts = [row for row in manifest if row['split'] == split][:args.max_per_split]
            ids = [row['prompt_id'] for row in prompts]
            arrays[f'{split}__prompt_ids'] = np.array(ids)
            for qid in vq:
                rows = []
                for i, row in enumerate(prompts, 1):
                    rows.append(agent.vega.features(row['prompt'], vq[qid]))
                    if i % args.progress_every == 0 or i == len(prompts):
                        print(f'{time.strftime("%H:%M:%S")} {split} {qid} {i}/{len(prompts)} '
                              f'elapsed {time.perf_counter() - started:.0f}s', flush=True)
                arrays[f'{split}__{qid}'] = np.stack(rows).astype(np.float32)
            meta['splits'][split] = len(ids)
    except BaseException:
        args.output.unlink(missing_ok=True)
        raise
    meta['elapsed_s'] = time.perf_counter() - started
    meta['feature_dim'] = int(next(v for k, v in arrays.items() if not k.endswith('prompt_ids')).shape[1])
    args.output.unlink()
    with args.output.open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    args.output.with_suffix('.json').write_text(json.dumps(meta, indent=2) + '\n')
    print(json.dumps({'output': str(args.output), 'elapsed_s': round(meta['elapsed_s'], 1),
                      'feature_dim': meta['feature_dim'], 'splits': meta['splits']}), flush=True)


if __name__ == '__main__':
    main()
