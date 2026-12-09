"""Workflow 3: Prospect research from locally saved data."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import (
    get_product,
    get_prospect,
    save_prospect_research,
    update_prospect_embedding,
)
from harvey.local_ai.embeddings import embed_text, to_blob
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.ollama_client import LocalModelUnavailable
from harvey.local_ai.schemas import ProspectResearchOutput
from harvey.rules.fallbacks import rule_research


async def _ensure_prospect_embedding(prospect: dict, db_path: Path | None = None) -> None:
    if prospect.get("has_embedding"):
        return
    doc = (
        f"{prospect.get('company_name', '')} {prospect.get('industry', '')} "
        f"{prospect.get('role', '')} {prospect.get('raw_text', '')[:1500]}"
    )
    vec, _ = embed_text(doc, allow_download=False)
    blob = to_blob(vec)
    if blob:
        await update_prospect_embedding(prospect["id"], blob, db_path=db_path)


async def research_prospect(
    gateway: LocalAIGateway,
    prospect_id: str,
    product_id: str,
    model_override: str | None = None,
    allow_rule_fallback: bool = False,
    db_path: Path | None = None,
) -> dict:
    prospect = await get_prospect(prospect_id, db_path=db_path)
    if not prospect:
        raise ValueError(f"Prospect {prospect_id!r} not found.")
    product = await get_product(product_id, db_path=db_path)
    if not product:
        raise ValueError(f"Product {product_id!r} not found.")

    await _ensure_prospect_embedding(prospect, db_path=db_path)

    user_prompt = (
        f"Target Product: {product['name']} — {product['description']}\n\n"
        f"Prospect Company: {prospect['company_name']} ({prospect['domain']})\n"
        f"Industry: {prospect['industry']} | Size: {prospect['size']} | Location: {prospect['location']}\n"
        f"Contact: {prospect['contact_name']} ({prospect['role']})\n"
        f"Pre-detected Tech Stack: {', '.join(prospect.get('tech_stack') or []) or 'none'}\n\n"
        f"Saved Local Website & Profile Text:\n{(prospect.get('raw_text') or '')[:3200]}"
    )

    try:
        result, model_used, log_id = await gateway.run_structured(
            task="prospect_research",
            system_prompt=load_prompt("research"),
            user_prompt=user_prompt,
            schema_model=ProspectResearchOutput,
            temperature=0.15,
            think=False,
            model_override=model_override,
        )
        return await save_prospect_research(
            prospect_id=prospect_id,
            product_id=product_id,
            summary=result.summary,
            tech_hints=result.tech_hints,
            news=result.recent_events,
            pain_clues=result.pain_clues,
            method="llm",
            model=model_used,
            log_id=log_id,
            db_path=db_path,
        )
    except LocalModelUnavailable:
        if not allow_rule_fallback:
            raise
        fb = rule_research(prospect)
        return await save_prospect_research(
            prospect_id=prospect_id,
            product_id=product_id,
            summary=fb["summary"],
            tech_hints=fb["tech_hints"],
            news=fb["news"],
            pain_clues=fb["pain_clues"],
            method="rule",
            model="rule-based",
            log_id="",
            db_path=db_path,
        )
