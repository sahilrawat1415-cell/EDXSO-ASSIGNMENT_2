"""Workflows 5 & 6: Problem statements & personalised email drafts (draft-only)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from harvey.agents.outreach import generate_email_draft
from harvey.agents.problems import generate_problem_statement
from harvey.api._errors import raise_ollama_503
from harvey.db.repository import list_email_drafts, update_email_draft
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import ExternalHostForbidden, LocalModelUnavailable

router = APIRouter(prefix="/api/emails", tags=["emails"])


class ProblemRequest(BaseModel):
    prospect_id: str
    product_id: str
    mode: Literal["llm", "rule"] = "llm"


class EmailGenerateRequest(BaseModel):
    prospect_id: str
    product_id: str


class DraftPatchPayload(BaseModel):
    subject: str | None = None
    body: str | None = None
    status: Literal["draft", "approved", "rejected"] | None = None


@router.get("")
async def read_emails(product_id: str | None = None):
    return {"drafts": await list_email_drafts(product_id=product_id)}


@router.post("/problem")
async def run_problem_statement(body: ProblemRequest):
    gw = LocalAIGateway()
    try:
        draft = await generate_problem_statement(
            gw,
            prospect_id=body.prospect_id,
            product_id=body.product_id,
            allow_rule_fallback=(body.mode == "rule"),
        )
        return {"draft": draft}
    except ValueError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 400, detail=str(exc))
    except LocalModelUnavailable as exc:
        await raise_ollama_503("problem_statement", body.model_dump(), exc)
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/generate")
async def run_email_generation(body: EmailGenerateRequest):
    gw = LocalAIGateway()
    try:
        draft = await generate_email_draft(
            gw,
            prospect_id=body.prospect_id,
            product_id=body.product_id,
        )
        return {"draft": draft}
    except ValueError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 400, detail=str(exc))
    except LocalModelUnavailable as exc:
        await raise_ollama_503(
            "personalised_email",
            {"prospect_id": body.prospect_id, "product_id": body.product_id},
            exc,
        )
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.patch("/{draft_id}")
async def patch_draft(draft_id: str, body: DraftPatchPayload):
    updated = await update_email_draft(
        draft_id,
        subject=body.subject,
        body=body.body,
        status=body.status,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Draft not found.")
    return {"draft": updated}
