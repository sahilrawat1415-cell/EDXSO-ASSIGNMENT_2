"""Workflow 8: Sample & custom reply classification."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from harvey.agents.replies import classify_reply
from harvey.api._errors import raise_ollama_503, raise_ollama_503_batch
from harvey.db.repository import list_replies
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import ExternalHostForbidden, LocalModelUnavailable
from harvey.research.importer import load_sample_replies

router = APIRouter(prefix="/api/replies", tags=["replies"])


class ReplyClassifyRequest(BaseModel):
    text: str | None = None
    prospect_name: str = ""
    company_name: str = ""
    sender_email: str = ""
    sample_ids: list[str] | None = None
    classify_all_samples: bool = False
    mode: Literal["llm", "rule"] = "llm"


@router.get("")
async def read_replies():
    return {
        "replies": await list_replies(),
        "samples": load_sample_replies(),
    }


@router.post("/classify")
async def run_reply_classification(body: ReplyClassifyRequest):
    gw = LocalAIGateway()
    allow_rule = body.mode == "rule"

    if body.text and body.text.strip():
        try:
            row = await classify_reply(
                gw,
                text=body.text.strip(),
                prospect_name=body.prospect_name,
                company_name=body.company_name,
                sender_email=body.sender_email,
                allow_rule_fallback=allow_rule,
            )
            return {"replies": [row], "mode": body.mode}
        except LocalModelUnavailable as exc:
            await raise_ollama_503(
                "reply_classification",
                {
                    "text": body.text.strip(),
                    "prospect_name": body.prospect_name,
                    "company_name": body.company_name,
                    "sender_email": body.sender_email,
                },
                exc,
            )
        except ExternalHostForbidden as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    samples = load_sample_replies()
    if body.sample_ids:
        wanted = set(body.sample_ids)
        samples = [s for s in samples if s["id"] in wanted]
    elif not body.classify_all_samples:
        samples = samples[:6]

    if not samples:
        raise HTTPException(status_code=400, detail="Provide reply text or sample_ids.")

    results = []
    for idx, s in enumerate(samples):
        try:
            results.append(
                await classify_reply(
                    gw,
                    text=s["text"],
                    prospect_name=s.get("prospect_name", ""),
                    company_name=s.get("company_name", ""),
                    sender_email=s.get("sender_email", ""),
                    reply_id=s["id"],
                    allow_rule_fallback=allow_rule,
                )
            )
        except LocalModelUnavailable as exc:
            remaining = [
                {
                    "text": item["text"],
                    "prospect_name": item.get("prospect_name", ""),
                    "company_name": item.get("company_name", ""),
                    "sender_email": item.get("sender_email", ""),
                    "reply_id": item["id"],
                }
                for item in samples[idx:]
            ]
            await raise_ollama_503_batch("reply_classification", remaining, exc)
        except ExternalHostForbidden as exc:
            raise HTTPException(status_code=403, detail=str(exc))
    return {"replies": results, "mode": body.mode}
