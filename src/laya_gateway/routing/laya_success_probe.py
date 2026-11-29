"""Collect Laya per-tier success probabilities on train/validation prompts without routing.

This records the exact questions the laya-threshold router would ask, so thresholds can
later be chosen from saved validation evidence. It makes no generation request and
selects no tier.
"""
import argparse
import asyncio
import json
from dataclasses import replace
from pathlib import Path

from laya_gateway.config import from_env
from laya_gateway.evaluation.manifest import load
from .admission import request_for
from .contracts import RoutingError
from .evaluate import select_prompts
from .laya_runtime import LayaRuntime
from .laya_threshold import QUESTION_VERSION, SUCCESS_EVENT, success_probabilities

PROBE = 'laya-success-probe'
VERSION = '1'


async def collect(prompts, settings, *, max_decisions: int, runtime=None):
    runtime = runtime or LayaRuntime(settings)
    records = []
    try:
        for prompt in prompts[:max_decisions]:
            request = request_for(settings, ({'role': 'user', 'content': prompt.prompt},),
                                  settings.max_output_tokens, prompt.prompt_id)
            base = {'prompt_id': prompt.prompt_id, 'split': prompt.split, 'probe': PROBE,
                    'version': VERSION, 'question_version': QUESTION_VERSION,
                    'eligible_tiers': list(request.eligible_tiers)}
            try:
                probabilities, reply = await success_probabilities(settings, runtime, request)
                records.append(base | {'status': 'scored', 'probability_event': SUCCESS_EVENT,
                                       'probabilities': dict(probabilities),
                                       'decision_model': reply.model,
                                       'decision_duration_ms': reply.duration_ms,
                                       'usage': dict(reply.usage)})
            except (RoutingError, ValueError, asyncio.TimeoutError) as exc:
                records.append(base | {'status': 'error', 'error_category': type(exc).__name__,
                                       'error_message': str(exc),
                                       'cause_category': type(exc.__cause__).__name__
                                       if exc.__cause__ else None})
    finally:
        runtime.close()
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=Path('runs/day2-manifest.jsonl'))
    parser.add_argument('--split', choices=('train', 'validation'), default='validation')
    parser.add_argument('--max-prompts', type=int, required=True)
    parser.add_argument('--max-decisions', type=int, required=True)
    parser.add_argument('--prompt-id', action='append', default=[])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if min(args.max_prompts, args.max_decisions) < 1:
        parser.error('positive prompt and decision caps required')
    settings = from_env()
    if not settings.decision_enabled:
        parser.error('Laya probe requires the native model and positive local request/input caps')
    settings = replace(settings, laya_max_requests=min(settings.laya_max_requests, args.max_decisions))
    prompts = select_prompts(load(args.manifest, args.split), args.max_prompts, args.prompt_id)
    if not args.output.resolve().is_relative_to(Path('runs').resolve()):
        parser.error('private probe records must be saved under runs/')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = args.output.open('x')  # reserve before any Laya call
    except FileExistsError:
        parser.error(f'output path already exists: {args.output}')
    try:
        with stream:
            records = asyncio.run(collect(prompts, settings, max_decisions=args.max_decisions))
            for record in records:
                stream.write(json.dumps(record, sort_keys=True) + '\n')
    except BaseException:
        args.output.unlink(missing_ok=True)
        raise
    print(json.dumps({'path': str(args.output), 'probe': PROBE, 'attempted': len(records),
                      'scored': sum(r['status'] == 'scored' for r in records),
                      'errors': sum(r['status'] == 'error' for r in records)}))


if __name__ == '__main__':
    main()
