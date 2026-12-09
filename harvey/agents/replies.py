"""Workflow 8: Sample / inbound reply classification."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import save_reply
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.ollama_client import LocalModelUnavailable
from harvey.local_ai.schemas import ReplyClassificationOutput
from harvey.rules.fallbacks import rule_classify_reply


async def classify_reply(
    gateway: LocalAIGateway,
    text: str,
    prospect_name: str = "",
    company_name: str = "",
    sender_email: str = "",
    prospect_id: str = "",
    reply_id: str | None = None,
    model_override: str | None = None,
    allow_rule_fallback: bool = False,
    db_path: Path | None = None,
) -> dict:
    user_prompt = (
        f"From: {prospect_name or 'Prospect'} <{sender_email or 'unknown'}>\n"
        f"Company: {company_name or 'Unknown'}\n"
        f"Reply Body:\n{text}"
    )

    try:
        result, model_used, log_id = await gateway.run_structured(
            task="reply_classification",
            system_prompt=load_prompt("replies"),
            user_prompt=user_prompt,
            schema_model=ReplyClassificationOutput,
            temperature=0.15,
            think=False,
            model_override=model_override,
        )
        return await save_reply(
            text=text,
            label=result.label,
            sentiment=result.sentiment,
            next_action=result.next_action,
            confidence=result.confidence,
            rationale=result.rationale,
            prospect_id=prospect_id,
            prospect_name=prospect_name,
            company_name=company_name,
            sender_email=sender_email,
            method="llm",
            model=model_used,
            log_id=log_id,
            reply_id=reply_id,
            db_path=db_path,
        )
    except LocalModelUnavailable:
        if not allow_rule_fallback:
            raise
        fb = rule_classify_reply(text)
        return await save_reply(
            text=text,
            label=fb["label"],
            sentiment=fb["sentiment"],
            next_action=fb["next_action"],
            confidence=fb["confidence"],
            rationale=fb["rationale"],
            prospect_id=prospect_id,
            prospect_name=prospect_name,
            company_name=company_name,
            sender_email=sender_email,
            method="rule",
            model="rule-based",
            log_id="",
            reply_id=reply_id,
            db_path=db_path,
        )
