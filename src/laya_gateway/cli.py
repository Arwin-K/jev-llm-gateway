"""Command line entry point."""

import argparse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="laya-gateway", description="Local model routing with native Laya decisions")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="check configuration and backends")
    chat = sub.add_parser("chat", help="route and generate one local response")
    chat.add_argument("prompt")
    chat.add_argument("--model", choices=("small", "medium", "frontier", "auto"), default="auto")
    chat.add_argument("--max-tokens", type=int)
    chat.add_argument("--show-route", action="store_true", help="print the routing decision to stderr")
    web = chat.add_mutually_exclusive_group()
    web.add_argument("--web", dest="web", action="store_const", const=True,
                     help="add web results from the local SearXNG (make web-up)")
    web.add_argument("--no-web", dest="web", action="store_const", const=False, help="never use the web")
    sub.add_parser("ui", help="interactive terminal chat that routes every message (needs the ui extra)")
    route = sub.add_parser("route", help="show where auto routing would send a prompt, without generating")
    route.add_argument("prompt")
    route.add_argument("--max-tokens", type=int)
    smoke_parser = sub.add_parser("smoke", help="send one bounded local chat request")
    smoke_parser.add_argument("--tier", choices=("small", "medium", "auto"), default="auto")
    prepare = sub.add_parser("eval-prepare", help="download pinned benchmark snapshots and freeze manifest")
    prepare.add_argument("--offline", action="store_true", help="rebuild from existing data/day2_sources snapshots")
    prepare.add_argument("--previous", help="earlier manifest whose prompt IDs and splits must be unchanged")
    run = sub.add_parser("eval-run", help="bounded development tier evaluation")
    run.add_argument("--split", choices=("train", "validation"), default="validation")
    run.add_argument("--task", choices=("math", "choice", "code"), action="append", help="include only these task types; repeat to select more than one")
    run.add_argument("--prompt-id", action="append", help="include only these exact manifest prompt IDs; repeat for more than one")
    run.add_argument("--tier", choices=("small", "medium", "frontier"), action="append", required=True)
    run.add_argument("--max-prompts", type=int, required=True)
    run.add_argument("--max-requests", type=int, required=True)
    run.add_argument("--max-tokens", type=int, required=True)
    run.add_argument("--max-usd", type=float, default=0)
    run.add_argument("--output-tokens", type=int, default=512)
    run.add_argument("--concurrency", type=int, default=1)
    run.add_argument("--retries", type=int, default=0)
    run.add_argument("--paid-enabled", action="store_true")
    run.add_argument("--rate-file", help="dated sourced JSON API rates")
    report = sub.add_parser("eval-report", help="report saved quality observations")
    report.add_argument("--run", required=True)
    report.add_argument("--split", choices=("train", "validation"), default="validation")
    audit = sub.add_parser("eval-audit", help="export private pending-review CSV")
    audit.add_argument("--run", required=True)
    audit.add_argument("--split", choices=("train", "validation"), default="validation")
    serving = sub.add_parser("eval-serving", help="bounded client streaming baseline")
    serving.add_argument("--tier", choices=("small", "medium", "frontier"), required=True)
    serving.add_argument("--prompt", required=True)
    serving.add_argument("--requests", type=int, required=True)
    serving.add_argument("--arrival-interval", type=float, default=0)
    serving.add_argument("--concurrency", type=int, default=1)
    serving.add_argument("--output-tokens", type=int, default=128)
    serving.add_argument("--warmup", type=int, default=0)
    serving.add_argument("--cache-state", default="off")
    serving.add_argument("--placement", default="unknown")
    serving.add_argument("--model-condition", choices=("cold","warm","unverified"), default="unverified")
    serving.add_argument("--max-usd", type=float, default=0)
    serving.add_argument("--paid-enabled", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "doctor":
        from .diagnostics import doctor
        return doctor()
    elif args.command == "smoke":
        from .diagnostics import smoke
        return smoke(args.tier)
    elif args.command == "chat":
        from .chat import complete_local
        from .config import from_env
        import asyncio
        import sys
        try:
            result = asyncio.run(complete_local(from_env(), args.prompt, tier=args.model,
                                                max_tokens=args.max_tokens, web=args.web))
        except (ValueError, RuntimeError) as exc:
            parser.error(str(exc))
        if result.web_note:
            print(f"web: {result.web_note}", file=sys.stderr)
        if args.show_route:
            print(describe_route(result.tier, result.model, result.decision), file=sys.stderr)
            if result.web is not None:
                print(describe_web(result.web, result.web_floor), file=sys.stderr)
        print(result.answer)
        if result.web is not None:
            print("\nSources:\n" + "\n".join(result.web.citation_lines()))
        return 0
    elif args.command == "ui":
        from .config import from_env
        try:
            from .ui.app import run
        except ImportError:
            parser.error("the terminal UI needs the ui extra: uv sync --extra ui (make setup-laya includes it)")
        return run(from_env())
    elif args.command == "route":
        from .chat import decide
        from .config import from_env
        from .web import wants_web
        import asyncio
        import json
        settings = from_env()
        try:
            decision, closers = asyncio.run(decide(settings, args.prompt,
                                                   args.max_tokens or settings.max_output_tokens))
        except (ValueError, RuntimeError) as exc:
            parser.error(str(exc))
        for closer in closers:
            closer.close()
        print(json.dumps({"tier": decision.tier, "model": settings.backend(decision.tier).model,
                          "policy": decision.policy, "reason": decision.raw_value,
                          "fallback": decision.fallback_reason,
                          "probabilities": {k: round(v, 4) for k, v in decision.probabilities.items()},
                          "decision_ms": round(decision.duration_ms, 1),
                          "frontier_enabled": settings.frontier_enabled,
                          "web": {"would_use": wants_web(args.prompt, settings.web_mode),
                                  "mode": settings.web_mode, "searxng_url": settings.web_searxng_url}}, indent=2))
        return 0
    else:
        from .evaluation.commands import execute
        return execute(args)


def describe_web(context, floored):
    if context.kind == "page":
        what = f"read {context.query}"
    else:
        what = f"{len(context.sources)} search result(s), {context.pages_read} page(s) read"
    lift = "; raised from small to medium for a web answer" if floored else ""
    return f"web: {what} ({context.reason}){lift}"


def describe_route(tier, model, decision):
    if decision is None:
        return f"route: {tier} ({model}) [explicit]"
    detail = decision.raw_value if isinstance(decision.raw_value, str) else decision.policy
    extra = f"; {decision.fallback_reason}" if decision.fallback_reason and decision.fallback_reason != detail else ""
    return f"route: {tier} ({model}) via {decision.policy} in {decision.duration_ms:.0f} ms: {detail}{extra}"


if __name__ == "__main__":
    raise SystemExit(main())
