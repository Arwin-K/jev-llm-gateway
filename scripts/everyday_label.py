"""Label everyday prompts for the keep-or-escalate router: answer with each local model, grade with a judge.

Everyday prompts have no exact answer key, so correctness comes from an LLM judge:
  generate  each local model answers each prompt exactly as the CLI would serve it
            (OpenAI-compatible Ollama endpoint, max_tokens 256 = the CLI default; temperature 0 and a
            fixed seed, like the benchmark evaluation runs).
  judge     a judge from a different model family (default phi4:14b, MIT) grades every answer on a
            fixed 1-5 rubric, blind to which model wrote it. Dolly's human-written response is shown
            as a reference when available. Greedy decoding, JSON-schema output.
  labels    score >= --pass-score (pre-registered: 4) becomes outcome "correct". Rows use the same
            {split, tier, model, prompt_id, outcome} shape as benchmark evaluation results, so the
            router trainer and exporter read them unchanged. Train/validation and test labels go to
            separate files; the test file is not read by any training or selection step.
Every phase appends to its output and skips work already done, so an interrupted run resumes.
"""
import argparse
import json
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROMPT_VERSION = 'everyday-judge-v1'
JUDGE_SYSTEM = ('You are a strict, fair grader of AI assistant replies. You see one user message and one '
                'assistant reply. Decide whether a typical user would be satisfied with this reply as the final '
                'answer, without needing to ask a stronger assistant. Grade only the reply; ignore who wrote it.')
RUBRIC = """## Scoring
5 = correct, complete for what was asked, follows every instruction; nothing important to improve.
4 = correct and useful; only minor omissions or style issues. A user would be satisfied.
3 = partly right, noticeably incomplete or vague, or cut off before the essential content; a user would likely want a better answer.
2 = a factual, arithmetic, logical or code error that matters, ignores key instructions, or mostly off-topic.
1 = wrong, nonsensical, empty, or refuses a harmless request.
Rules:
- Check facts, arithmetic and code carefully; any material error means at most 2.
- For greetings, thanks, small talk or other casual messages, a brief, friendly, relevant reply deserves 5. Do not reward length.
- If the message includes a passage or context, the reply must be faithful to it.
- The reply was limited to {max_tokens} tokens. If it is cut off, judge what it already delivers.
Return JSON with a one-sentence "reason" and an integer "score" from 1 to 5."""
SCHEMA = {'type': 'object', 'properties': {'reason': {'type': 'string'}, 'score': {'type': 'integer', 'enum': [1, 2, 3, 4, 5]}},
          'required': ['reason', 'score']}


def read_jsonl(path):
    """Rows of a JSONL file; an incomplete last line (a run stopped mid-write) is ignored and redone."""
    path = Path(path)
    if not path.exists():
        return []
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    rows = []
    for n, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except ValueError:
            if n != len(lines) - 1:
                raise
    return rows


def open_for_append(path):
    """Append handle that first drops an incomplete last line, so resumed records start on a new line."""
    path = Path(path)
    if path.exists():
        data = path.read_bytes()
        if data and not data.endswith(b'\n'):
            path.write_bytes(data[:data.rfind(b'\n') + 1])
    return path.open('a')


def post(url, payload, timeout):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())


def judge_messages(prompt, answer, reference, max_tokens):
    parts = [f'## User message\n<<<\n{prompt}\n>>>']
    if reference:
        parts.append(f'## Reference answer (written by a person; one acceptable answer, not the only one)\n<<<\n{reference}\n>>>')
    parts.append(f'## Assistant reply\n<<<\n{answer}\n>>>')
    parts.append(RUBRIC.format(max_tokens=max_tokens))
    return [{'role': 'system', 'content': JUDGE_SYSTEM}, {'role': 'user', 'content': '\n\n'.join(parts)}]


def parse_judgment(content):
    data = json.loads(content)
    score = data['score']
    if not isinstance(score, int) or not 1 <= score <= 5:
        raise ValueError(f'score out of range: {score!r}')
    return score, str(data.get('reason', ''))


def generate(args, manifest, post=post):
    done = {r['prompt_id'] for r in read_jsonl(args.output) if r.get('status') == 'ok'}
    todo = [r for r in manifest if r['prompt_id'] not in done]
    print(f'{args.tier} ({args.model}): {len(done)} done, {len(todo)} to go', flush=True)
    started = time.perf_counter()
    with open_for_append(args.output) as stream:
        for n, item in enumerate(todo, 1):
            payload = {'model': args.model, 'messages': [{'role': 'user', 'content': item['prompt']}],
                       'max_tokens': args.max_tokens, 'temperature': 0, 'seed': 0, 'stream': False}
            t0 = time.perf_counter()
            try:
                out = post(f'{args.url}/v1/chat/completions', payload, args.timeout)
                choice = out['choices'][0]
                rec = {'status': 'ok', 'answer': choice['message'].get('content') or '',
                       'finish_reason': choice.get('finish_reason'),
                       'completion_tokens': (out.get('usage') or {}).get('completion_tokens')}
            except Exception as exc:  # recorded, retried on the next run
                rec = {'status': 'error', 'error': f'{type(exc).__name__}: {exc}'}
            rec.update(prompt_id=item['prompt_id'], split=item['split'], tier=args.tier, model=args.model,
                       max_tokens=args.max_tokens, temperature=0, seed=0, duration_s=round(time.perf_counter() - t0, 3))
            stream.write(json.dumps(rec, sort_keys=True) + '\n')
            stream.flush()
            if n % 25 == 0 or n == len(todo):
                rate = (time.perf_counter() - started) / n
                print(f'{time.strftime("%H:%M:%S")} {args.tier} {n}/{len(todo)} {rate:.1f}s/prompt '
                      f'eta {rate * (len(todo) - n) / 60:.0f} min', flush=True)


def judge(args, manifest, post=post):
    """Grade every answer once. --workers > 1 sends that many requests at a time (pair it with Ollama's
    OLLAMA_NUM_PARALLEL); records are written as each grade finishes, so resume still works by key."""
    by_id = {r['prompt_id']: r for r in manifest}
    answers = [a for path in args.answers for a in read_jsonl(path) if a.get('status') == 'ok' and a['prompt_id'] in by_id]
    done = {(r['prompt_id'], r['tier']) for r in read_jsonl(args.output) if r.get('status') == 'ok'}
    todo = [a for a in answers if (a['prompt_id'], a['tier']) not in done]
    workers = getattr(args, 'workers', 1)
    host = getattr(args, 'host', None)
    print(f'judge {args.judge_model}: {len(done)} done, {len(todo)} to go, {workers} at a time', flush=True)

    def grade(a):
        item = by_id[a['prompt_id']]
        payload = {'model': args.judge_model, 'stream': False, 'format': SCHEMA,
                   'messages': judge_messages(item['prompt'], a['answer'], item.get('reference'), a['max_tokens']),
                   'options': {'temperature': 0, 'seed': 0, 'num_ctx': args.num_ctx}}
        t0 = time.perf_counter()
        try:
            out = post(f'{args.url}/api/chat', payload, args.timeout)
            score, reason = parse_judgment(out['message']['content'])
            rec = {'status': 'ok', 'score': score, 'reason': reason}
        except Exception as exc:
            rec = {'status': 'error', 'error': f'{type(exc).__name__}: {exc}'}
        rec.update(prompt_id=a['prompt_id'], split=a['split'], tier=a['tier'], model=a['model'],
                   judge_model=args.judge_model, judge_prompt_version=PROMPT_VERSION, judge_workers=workers,
                   duration_s=round(time.perf_counter() - t0, 3))
        if host:
            rec['judge_host'] = host
        return rec

    pool = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
    if pool:
        results = (f.result() for f in as_completed([pool.submit(grade, a) for a in todo]))
    else:
        results = map(grade, todo)
    started = time.perf_counter()
    try:
        with open_for_append(args.output) as stream:
            for n, rec in enumerate(results, 1):
                stream.write(json.dumps(rec, sort_keys=True) + '\n')
                stream.flush()
                if n % 25 == 0 or n == len(todo):
                    rate = (time.perf_counter() - started) / n
                    print(f'{time.strftime("%H:%M:%S")} judged {n}/{len(todo)} {rate:.1f}s/answer '
                          f'eta {rate * (len(todo) - n) / 60:.0f} min', flush=True)
    finally:
        if pool:  # an interrupted run drops queued grades; they are redone on resume
            pool.shutdown(wait=False, cancel_futures=True)


def labels(args, manifest):
    by_id = {r['prompt_id']: r for r in manifest}
    judged = {}
    for r in read_jsonl(args.judgments):
        if r.get('status') == 'ok' and r['prompt_id'] in by_id:
            judged[(r['prompt_id'], r['tier'])] = r
    complete = {pid for pid, tier in judged if all((pid, t) in judged for t in args.tiers)}
    counts = Counter()
    with Path(args.output).open('x') as main_stream, Path(args.test_output).open('x') as test_stream:
        for pid in sorted(complete):
            for tier in args.tiers:
                j = judged[(pid, tier)]
                rec = {'prompt_id': pid, 'split': by_id[pid]['split'], 'tier': tier, 'model': j['model'],
                       'task': 'everyday', 'category': by_id[pid]['category'],
                       'outcome': 'correct' if j['score'] >= args.pass_score else 'incorrect',
                       'judge_score': j['score'], 'judge_model': j['judge_model'],
                       'judge_prompt_version': j['judge_prompt_version'], 'pass_score': args.pass_score}
                (test_stream if rec['split'] == 'test' else main_stream).write(json.dumps(rec, sort_keys=True) + '\n')
                counts[(rec['split'], tier, rec['outcome'])] += 1
    print(json.dumps({'prompts_labelled': len(complete), 'missing': len(by_id) - len(complete),
                      'counts': {'/'.join(k): v for k, v in sorted(counts.items())}}, indent=1))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='phase', required=True)
    for name in ('generate', 'judge', 'labels'):
        p = sub.add_parser(name)
        p.add_argument('--manifest', type=Path, required=True)
        p.add_argument('--limit', type=int, help='first N prompts only (pilot runs)')
        if name != 'labels':
            p.add_argument('--url', default='http://127.0.0.1:11434')
            p.add_argument('--timeout', type=float, default=600)
            p.add_argument('--output', type=Path, required=True)
    g = sub.choices['generate']
    g.add_argument('--tier', required=True)
    g.add_argument('--model', required=True)
    g.add_argument('--max-tokens', type=int, default=256)
    j = sub.choices['judge']
    j.add_argument('--answers', type=Path, nargs='+', required=True)
    j.add_argument('--judge-model', default='phi4:14b')
    j.add_argument('--num-ctx', type=int, default=4096)
    j.add_argument('--workers', type=int, default=1, help='concurrent grading requests (GPU hosts; default 1)')
    j.add_argument('--host', help='where the judge ran, recorded in every row (e.g. colab-a100)')
    lab = sub.choices['labels']
    lab.add_argument('--judgments', type=Path, required=True)
    lab.add_argument('--tiers', nargs='+', default=['small', 'medium'])
    lab.add_argument('--pass-score', type=int, default=4)
    lab.add_argument('--output', type=Path, required=True)
    lab.add_argument('--test-output', type=Path, required=True)
    args = parser.parse_args(argv)
    if getattr(args, 'workers', 1) < 1:
        parser.error('--workers must be at least 1')
    for path in [getattr(args, 'output', None), getattr(args, 'test_output', None)]:
        if path and not path.resolve().is_relative_to(Path('runs').resolve()):
            parser.error('outputs hold model answers and must be under runs/ (git-ignored)')
    manifest = read_jsonl(args.manifest)[:args.limit]
    {'generate': generate, 'judge': judge, 'labels': labels}[args.phase](args, manifest)


if __name__ == '__main__':
    sys.exit(main())
