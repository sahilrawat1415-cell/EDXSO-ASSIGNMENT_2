"""Workflows 3, 4, 7 & Full Pipeline Runner."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from harvey.agents.research import research_prospect
from harvey.agents.runner import run_full_pipeline
from harvey.agents.scoring import score_prospect
from harvey.agents.signals import classify_signals
from harvey.api._errors import raise_ollama_503, raise_ollama_503_batch
from harvey.db.repository import (
    list_pipeline_scores,
    list_products,
    list_prospect_research,
    list_prospects,
    list_signals,
)
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import ExternalHostForbidden, LocalModelUnavailable

router = APIRouter(prefix="/api", tags=["pipeline"])


class PairBatchRequest(BaseModel):
    product_id: str | None = None
    prospect_ids: list[str] | None = None
    limit: int | None = None
    mode: Literal["llm", "rule"] = "llm"


class RunAllRequest(BaseModel):
    prospect_limit: int | None = 8
    email_limit: int = 5
    reply_limit: int = 6
    product_ids: list[str] | None = None
    prospect_ids: list[str] | None = None


async def _resolve_pairs(body: PairBatchRequest) -> tuple[list[dict], list[dict]]:
    products = await list_products()
    if body.product_id:
        products = [p for p in products if p["id"] == body.product_id]
    prospects = await list_prospects()
    if body.prospect_ids:
        wanted = set(body.prospect_ids)
        prospects = [p for p in prospects if p["id"] in wanted]
    if body.limit and body.limit > 0:
        prospects = prospects[: body.limit]
    if not products or not prospects:
        raise HTTPException(status_code=400, detail="Need at least one product and one prospect.")
    return prospects, products


@router.get("/research")
async def read_research(product_id: str | None = None):
    return {"research": await list_prospect_research(product_id=product_id)}


@router.post("/research/run")
async def run_research(body: PairBatchRequest):
    prospects, products = await _resolve_pairs(body)
    gw = LocalAIGateway()
    allow_rule = body.mode == "rule"
    pairs = [(pr["id"], prod["id"]) for pr in prospects for prod in products]
    results = []
    for idx, (prospect_id, product_id) in enumerate(pairs):
        try:
            results.append(
                await research_prospect(gw, prospect_id, product_id, allow_rule_fallback=allow_rule)
            )
        except LocalModelUnavailable as exc:
            remaining = [{"prospect_id": p_id, "product_id": pr_id} for p_id, pr_id in pairs[idx:]]
            await raise_ollama_503_batch("prospect_research", remaining, exc)
        except ExternalHostForbidden as exc:
            raise HTTPException(status_code=403, detail=str(exc))
    return {"count": len(results), "mode": body.mode, "research": results}


@router.get("/signals")
async def read_signals(prospect_id: str | None = None, product_id: str | None = None):
    return {"signals": await list_signals(prospect_id=prospect_id, product_id=product_id)}


@router.post("/signals/run")
async def run_signals(body: PairBatchRequest):
    prospects, products = await _resolve_pairs(body)
    gw = LocalAIGateway()
    allow_rule = body.mode == "rule"
    pairs = [(pr["id"], prod["id"]) for pr in prospects for prod in products]
    all_rows = []
    for idx, (prospect_id, product_id) in enumerate(pairs):
        try:
            rows = await classify_signals(gw, prospect_id, product_id, allow_rule_fallback=allow_rule)
            all_rows.extend(rows)
        except LocalModelUnavailable as exc:
            remaining = [{"prospect_id": p_id, "product_id": pr_id} for p_id, pr_id in pairs[idx:]]
            await raise_ollama_503_batch("buying_signals", remaining, exc)
        except ExternalHostForbidden as exc:
            raise HTTPException(status_code=403, detail=str(exc))
    return {"count": len(all_rows), "mode": body.mode, "signals": all_rows}


@router.post("/scoring/run")
async def run_scoring(body: PairBatchRequest):
    prospects, products = await _resolve_pairs(body)
    gw = LocalAIGateway()
    allow_rule = body.mode == "rule"
    pairs = [(pr["id"], prod["id"]) for pr in prospects for prod in products]
    scored = []
    for idx, (prospect_id, product_id) in enumerate(pairs):
        try:
            scored.append(
                await score_prospect(gw, prospect_id, product_id, allow_rule_fallback=allow_rule)
            )
        except LocalModelUnavailable as exc:
            remaining = [{"prospect_id": p_id, "product_id": pr_id} for p_id, pr_id in pairs[idx:]]
            await raise_ollama_503_batch("prospect_scoring", remaining, exc)
        except ExternalHostForbidden as exc:
            raise HTTPException(status_code=403, detail=str(exc))
    return {"count": len(scored), "mode": body.mode, "scores": scored}


@router.get("/pipeline")
async def read_pipeline(product: str | None = None, best_only: bool = True):
    rows = await list_pipeline_scores(product_id=product or None, best_per_prospect=best_only)
    tier_counts = {"A": 0, "B": 0, "C": 0}
    for r in rows:
        t = r.get("tier", "C")
        if t in tier_counts:
            tier_counts[t] += 1
    return {"pipeline": rows, "tiers": tier_counts, "count": len(rows)}


@router.post("/pipeline/run-all")
async def run_all(body: RunAllRequest):
    gw = LocalAIGateway()
    try:
        summary = await run_full_pipeline(
            gw,
            prospect_limit=body.prospect_limit,
            email_limit=body.email_limit,
            reply_limit=body.reply_limit,
            prospect_ids=body.prospect_ids,
            product_ids=body.product_ids,
        )
        return {"ok": True, **summary}
    except LocalModelUnavailable as exc:
        await raise_ollama_503("full_pipeline", body.model_dump(), exc)
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
