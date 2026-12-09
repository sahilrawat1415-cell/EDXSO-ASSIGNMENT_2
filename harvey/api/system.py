"""System status, hardware detection, model control, logs, and task queue."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from harvey.db.repository import (
    count_queued_tasks,
    get_company,
    get_inference_stats,
    list_email_drafts,
    list_icps,
    list_inference_logs,
    list_pipeline_scores,
    list_products,
    list_prospects,
    list_replies,
    list_tasks,
    set_setting,
)
from harvey.local_ai.embeddings import embedding_status
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.hardware import detect_hardware, load_models_config
from harvey.local_ai.ollama_client import (
    ExternalHostForbidden,
    check_health,
    cli_list_models,
    cli_pull_model,
)
from harvey.queue.worker import drain_queue_once

router = APIRouter(prefix="/api", tags=["system"])


class ModelSelectPayload(BaseModel):
    model: str
    pull_via_cli: bool = False


@router.get("/system/hardware")
async def read_hardware():
    hw = (await asyncio.to_thread(detect_hardware)).to_dict()
    cfg = load_models_config()
    return {"hardware": hw, "tiers": cfg.get("tiers", {})}


@router.get("/system/status")
async def read_system_status():
    gw = LocalAIGateway()
    hw = (await asyncio.to_thread(detect_hardware)).to_dict()
    active_model = await gw.resolve_model()
    ollama = await check_health(model=active_model)
    cli_models = await asyncio.to_thread(cli_list_models) if ollama.available else []
    emb_status = await asyncio.to_thread(embedding_status)
    queued = await count_queued_tasks()
    stats = await get_inference_stats()
    company = await get_company()
    products = await list_products()
    icps = await list_icps()
    prospects = await list_prospects()
    scores = await list_pipeline_scores(best_per_prospect=True)
    drafts = await list_email_drafts()
    replies = await list_replies()

    return {
        "ollama": ollama.to_dict(),
        "cli_models": cli_models,
        "active_model": active_model,
        "hardware": hw,
        "embeddings": emb_status,
        "queued_tasks": queued,
        "inference_stats": stats,
        "counts": {
            "has_company": bool(company),
            "products": len(products),
            "icps": len(icps),
            "prospects": len(prospects),
            "scored": len(scores),
            "drafts": len(drafts),
            "replies": len(replies),
        },
        "zero_cost_compliant": True,
        "sending_implemented": False,
    }


@router.post("/system/model")
async def select_model(body: ModelSelectPayload):
    model_name = body.model.strip()
    if not model_name:
        raise HTTPException(status_code=400, detail="Model name cannot be empty.")
    pull_output = ""
    if body.pull_via_cli:
        ok, pull_output = await asyncio.to_thread(cli_pull_model, model_name)
        if not ok:
            raise HTTPException(status_code=500, detail=f"ollama pull failed: {pull_output}")
    await set_setting("active_model", model_name)
    health = await check_health(model=model_name)
    return {"active_model": model_name, "ollama": health.to_dict(), "pull_output": pull_output}


@router.get("/system/logs")
async def read_logs(limit: int = 100):
    return {
        "logs": await list_inference_logs(limit=limit),
        "stats": await get_inference_stats(),
    }


@router.get("/queue")
async def read_queue(limit: int = 100):
    return {
        "tasks": await list_tasks(limit=limit),
        "queued_count": await count_queued_tasks(),
    }


@router.post("/queue/drain")
async def drain_queue_now():
    try:
        res = await drain_queue_once()
        return {"ok": True, **res}
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))
