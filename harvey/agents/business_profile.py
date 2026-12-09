"""Workflow 1: Business profile generation from locally stored company info."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import get_company, save_business_profile
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.schemas import BusinessProfileOutput


async def generate_business_profile(
    gateway: LocalAIGateway,
    company_id: str | None = None,
    model_override: str | None = None,
    db_path: Path | None = None,
) -> dict:
    company = await get_company(company_id, db_path=db_path)
    if not company:
        raise ValueError("No company configured yet. Save company details first.")

    pages_text = "\n\n".join(
        f"[{p.get('title') or p.get('url') or 'page'}]\n{(p.get('text') or '')[:1500]}"
        for p in (company.get("raw_pages") or [])[:4]
    )
    user_prompt = (
        f"Company Name: {company['name']}\n"
        f"Website: {company['website']}\n"
        f"About Text:\n{company['about_text']}\n\n"
        f"Saved Website Pages:\n{pages_text or '(none stored)'}"
    )

    result, model_used, log_id = await gateway.run_structured(
        task="business_profile",
        system_prompt=load_prompt("business_profile"),
        user_prompt=user_prompt,
        schema_model=BusinessProfileOutput,
        temperature=0.2,
        think=False,
        model_override=model_override,
    )

    return await save_business_profile(
        company_id=company["id"],
        summary=result.summary,
        value_props=result.value_props,
        target_industries=result.target_industries,
        differentiators=result.differentiators,
        method="llm",
        model=model_used,
        log_id=log_id,
        db_path=db_path,
    )
