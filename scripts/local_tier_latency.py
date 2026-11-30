"""Measure warm, sequential generation latency per local tier (the cost side of routing).

Sends the same N train prompts (never validation or test) to each configured local Ollama tier
through its loopback OpenAI-compatible endpoint, one tier at a time after warm-up requests, and
records wall time and completion tokens. Answers are not scored or saved. No paid endpoint is
called: the script refuses non-loopback URLs.
"""
import argparse
import json
import statistics
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

TIERS = {'small': ('LAYA_GATEWAY_SMALL_URL', 'LAYA_GATEWAY_SMALL_MODEL'),
         'medium': ('LAYA_GATEWAY_MEDIUM_URL', 'LAYA_GATEWAY_MEDIUM_MODEL')}


def pct(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + .5))]


def main(argv=None):
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--prompts', type=int, default=30)
    parser.add_argument('--warmup', type=int, default=2)
    parser.add_argument('--max-tokens', type=int, default=512)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')
    rows = [json.loads(line) for line in args.manifest.read_text().splitlines() if line.strip()]
    train = [r for r in rows if r['split'] == 'train']
    # Spread across tasks deterministically: every k-th train prompt.
    step = max(1, len(train) // (args.prompts + args.warmup))
    picked = train[::step][:args.prompts + args.warmup]
    report = {'run_id': args.run_id, 'split_used': 'train', 'prompts': args.prompts, 'warmup': args.warmup,
              'max_tokens': args.max_tokens, 'order': 'sequential, one tier at a time', 'tiers': {}}
    with httpx.Client(timeout=300) as client:
        for tier, (url_key, model_key) in TIERS.items():
            url, model = os.environ[url_key].rstrip('/'), os.environ[model_key]
            if urlparse(url).hostname not in {'127.0.0.1', 'localhost', '::1'}:
                raise SystemExit(f'{tier}: refusing non-loopback endpoint {url}')
            times, tokens = [], []
            for i, row in enumerate(picked):
                started = time.perf_counter()
                resp = client.post(f'{url}/chat/completions', json={
                    'model': model, 'messages': [{'role': 'user', 'content': row['prompt']}],
                    'max_tokens': args.max_tokens, 'stream': False, 'temperature': 0})
                resp.raise_for_status()
                elapsed = time.perf_counter() - started
                if i >= args.warmup:
                    times.append(elapsed)
                    tokens.append(resp.json().get('usage', {}).get('completion_tokens'))
            report['tiers'][tier] = {
                'model': model, 'n': len(times), 'median_s': statistics.median(times),
                'mean_s': statistics.mean(times), 'p90_s': pct(times, .9), 'total_s': sum(times),
                'median_completion_tokens': statistics.median([t for t in tokens if t is not None]),
                'seconds_per_completion_token': sum(times) / max(1, sum(t or 0 for t in tokens))}
            print(json.dumps({tier: report['tiers'][tier]}), flush=True)
    s, m = report['tiers']['small'], report['tiers']['medium']
    report['medium_over_small_mean_time'] = m['mean_s'] / s['mean_s']
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
