"""Native model diagnostics and one-request CLI smoke check."""
import asyncio
import json

import httpx

from .chat import complete_local
from .config import ConfigError, from_env
from .ollama import loaded_models, model_status
from .routing.laya_runtime import LayaRuntime


def frontier_status(settings):
    """Readiness of the user's paid frontier backend; never contacts the provider."""
    backend = settings.frontier
    return {"enabled": settings.frontier_enabled, "model": backend.model,
            "endpoint_host": backend.base_url.split("/")[2],
            "api_key_set": bool(backend.api_key),
            "caps": {"requests": settings.frontier_max_requests, "tokens": settings.frontier_max_tokens,
                     "usd": settings.frontier_max_usd},
            "rates_usd_per_million": {"input": settings.frontier_input_usd_per_million,
                                      "output": settings.frontier_output_usd_per_million}}


def router_status(settings, *, load=True):
    """Whether the success router artifact is valid and trained for the configured models."""
    from .routing.success_router import RouterArtifactError, build, load_manifest
    from pathlib import Path
    status = {"policy": "success-cascade", "artifact": settings.router_artifact, "target": settings.router_target}
    try:
        manifest = load_manifest(Path(settings.router_artifact)) if settings.router_artifact else None
        if manifest is None:
            raise RouterArtifactError("LAYA_GATEWAY_ROUTER_ARTIFACT is not set")
        status.update(trained_for=dict(manifest.backend_models), run_id=manifest.run_id,
                      thresholds=dict(manifest.thresholds_for(settings.router_target)))
        if load:
            router = build(settings)
            status["device"] = getattr(router.scorer, "device", None)
        status["available"] = True
    except (RouterArtifactError, ValueError) as exc:
        status.update(available=False, reason=str(exc))
    return status


async def _doctor():
    settings = from_env()
    if settings.router_policy == "success-cascade":
        from .web import status as web_status
        report = {"decision": router_status(settings), "frontier": frontier_status(settings),
                  "web": await web_status(settings), "tiers": {}}
        await _local_tiers(settings, report)
        return report
    import torch
    accelerator_available = None
    if settings.laya_device == "mps":
        accelerator_available = torch.backends.mps.is_available()
    elif settings.laya_device.startswith("cuda"):
        accelerator_available = torch.cuda.is_available()
    requested_device = settings.laya_device
    actual_device = ("cpu" if accelerator_available is False else requested_device)
    report = {"decision": {"provider": "native-laya", "model": settings.laya_model,
                           "device_requested": requested_device, "device_used": actual_device,
                           "accelerator_available": accelerator_available, "available": False}, "tiers": {}}
    await _local_tiers(settings, report)
    runtime = LayaRuntime(settings)
    try:
        await runtime.initialize()
        report["decision"].update(available=True, loaded=True)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        report["decision"].update(available=False, reason=type(exc).__name__)
    finally:
        runtime.close()
    return report


async def _local_tiers(settings, report):
    async with httpx.AsyncClient(timeout=3) as client:
        for tier in ("small", "medium"):
            backend = settings.backend(tier)
            try:
                status = await model_status(client, backend)
                status["loaded_models"] = await loaded_models(client, backend)
            except (httpx.HTTPError, ValueError) as exc:
                status = {"model": backend.model, "installed": False, "reason": type(exc).__name__}
            report["tiers"][tier] = status


def doctor():
    try:
        report = asyncio.run(_doctor())
    except ConfigError as exc:
        print(f"configuration error: {exc}")
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["decision"]["available"] and all(
        item.get("installed") for item in report["tiers"].values()) else 1


def smoke(tier="auto"):
    try:
        result = asyncio.run(complete_local(from_env(), "Reply with one short greeting.", tier=tier,
                                            max_tokens=16))
        print(json.dumps({"tier": result.tier, "backend_model": result.model,
                          "decision_ms": result.decision_ms, "answer": result.answer}))
        return 0
    except (httpx.HTTPError, KeyError, ValueError, RuntimeError) as exc:
        print(f"smoke failed: {type(exc).__name__}: {exc}")
        return 1
