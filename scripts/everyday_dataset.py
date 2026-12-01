"""Build the everyday-prompt manifest used to teach the router about normal chat traffic.

The benchmark-only router (GSM8K, MMLU, MBPP) could not tell "hello" from a proof request, because it
had never seen ordinary messages. This manifest mixes three open sources:
  - databricks-dolly-15k (CC BY-SA 3.0): an equal sample from each of its 8 task categories
    (open/closed/general QA, classification, brainstorming, extraction, summarization, creative
    writing). Its human-written response is kept as a grading reference only.
  - OpenAssistant oasst1 (Apache-2.0): English opening messages that real users wrote.
  - data/everyday_casual_v1.json (this repository): greetings, thanks, small talk and trivial tasks.
Each prompt belongs to a group (one Dolly row, one oasst conversation tree, or one casual intent with
its surface variants). Splits are assigned per group by hash: 70% train, 15% validation, 15% test, so
variants of one intent never straddle splits. Output rows follow runs/day2-manifest.jsonl.
"""
import argparse
import gzip
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

DOLLY_REVISION = 'bdd27f4d94b9c1f951818a7da7fd7aeea5dbff1a'
OASST_REVISION = 'fdf72ae0827c1cda404aff25b6603abec9e3399b'
SPLITS = ((70, 'train'), (85, 'validation'), (100, 'test'))


def split_of(group_id):
    bucket = int(hashlib.sha256(group_id.encode()).hexdigest(), 16) % 100
    return next(name for edge, name in SPLITS if bucket < edge)


def row(source, category, source_id, group_id, prompt, revision, reference=None):
    out = {'prompt_id': f'everyday:{source}:{source_id}', 'task': 'everyday', 'category': category,
           'source': source, 'source_id': str(source_id), 'source_revision': revision,
           'group_id': f'everyday:{group_id}', 'split': split_of(f'everyday:{group_id}'), 'prompt': prompt}
    if reference:
        out['reference'] = reference
    return out


def dolly_rows(path, per_category, max_chars, rng):
    by_cat = {}
    for i, line in enumerate(Path(path).read_text().splitlines()):
        item = json.loads(line)
        prompt = item['instruction'].strip()
        if item.get('context', '').strip():
            prompt += '\n\n' + item['context'].strip()
        if not item['instruction'].strip() or len(prompt) > max_chars:
            continue
        by_cat.setdefault(item['category'], []).append(
            row('dolly', item['category'], i, f'dolly:{i}', prompt, DOLLY_REVISION, item['response'].strip()))
    out = []
    for cat in sorted(by_cat):
        out += rng.sample(by_cat[cat], min(per_category, len(by_cat[cat])))
    return out


def oasst_rows(path, count, max_chars, rng):
    seen, pool = set(), []
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            m = json.loads(line)
            if m.get('parent_id') is not None or m.get('lang') != 'en' or m.get('deleted') or not m.get('review_result'):
                continue
            text = m['text'].strip()
            key = ' '.join(text.lower().split())
            toxic = (m.get('detoxify') or {}).get('toxicity') or 0
            if not text or key in seen or len(text) > max_chars or toxic > 0.3:
                continue
            seen.add(key)
            pool.append(row('oasst1', 'oasst', m['message_id'], f'oasst1:{m["message_tree_id"]}', text, OASST_REVISION))
    pool.sort(key=lambda r: r['prompt_id'])
    return rng.sample(pool, min(count, len(pool)))


def casual_rows(path):
    spec = json.loads(Path(path).read_text())
    out = []
    for cat, groups in spec['groups'].items():
        for g, variants in enumerate(groups):
            for v, text in enumerate(variants):
                out.append(row('casual', cat, f'{cat}:{g}:{v}', f'casual:{cat}:{g}', text, spec['version']))
    return out


def build(dolly, oasst, casual, *, per_category=80, oasst_count=400, max_chars=2000, seed=20261130):
    rng = random.Random(seed)
    rows = dolly_rows(dolly, per_category, max_chars, rng) + oasst_rows(oasst, oasst_count, max_chars, rng) + casual_rows(casual)
    rng.shuffle(rows)  # mixed order, so a pilot run over the first N prompts covers every source
    ids = [r['prompt_id'] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate prompt ids')
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dolly', type=Path, default=Path('data/everyday_sources/databricks-dolly-15k.jsonl'))
    parser.add_argument('--oasst', type=Path, default=Path('data/everyday_sources/2023-04-12_oasst_prompts.messages.jsonl.gz'))
    parser.add_argument('--casual', type=Path, default=Path('data/everyday_casual_v1.json'))
    parser.add_argument('--per-category', type=int, default=80)
    parser.add_argument('--oasst-count', type=int, default=400)
    parser.add_argument('--max-chars', type=int, default=2000)
    parser.add_argument('--seed', type=int, default=20261130)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f'output already exists: {args.output}')
    rows = build(args.dolly, args.oasst, args.casual, per_category=args.per_category,
                 oasst_count=args.oasst_count, max_chars=args.max_chars, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        for r in rows:
            stream.write(json.dumps(r, sort_keys=True) + '\n')
    print(json.dumps({'output': str(args.output), 'prompts': len(rows),
                      'by_split': Counter(r['split'] for r in rows),
                      'by_source': Counter(r['source'] for r in rows),
                      'by_category': Counter(r['category'] for r in rows)}, indent=1))


if __name__ == '__main__':
    main()
