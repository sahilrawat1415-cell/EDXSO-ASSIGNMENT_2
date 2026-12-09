"""Workflow 4: Product-specific buying-signal classification."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import (
    get_icp,
    get_product,
    get_prospect,
    get_prospect_research,
    replace_signals,
)
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.ollama_client import LocalModelUnavailable
from harvey.local_ai.schemas import SignalClassificationOutput
from harvey.rules.fallbacks import rule_signals


async def classify_signals(
    gateway: LocalAIGateway,
    prospect_id: str,
    product_id: str,
    model_override: str | None = None,
    allow_rule_fallback: bool = False,
    db_path: Path | None = None,
) -> list[dict]:
    prospect = await get_prospect(prospect_id, db_path=db_path)
    product = await get_product(product_id, db_path=db_path)
    if not prospect or not product:
        raise ValueError("Prospect or product not found.")

    icp = await get_icp(product_id, db_path=db_path)
    candidate_signals = (icp or {}).get("signals") or [
        "Manual quoting or static contact forms",
        "Active hiring or multi-location expansion",
        "Running paid ads or marketing tracking stack",
    ]
    research = await get_prospect_research(prospect_id, product_id, db_path=db_path)

    user_prompt = (
        f"Product: {product['name']}\n"
        f"Candidate ICP Signals to Evaluate:\n- " + "\n- ".join(candidate_signals) + "\n\n"
        f"Prospect: {prospect['company_name']} ({prospect['industry']}, {prospect['size']})\n"
        f"Detected Tech Stack: {', '.join(prospect.get('tech_stack') or []) or 'none'}\n"
        f"Research Summary: {(research or {}).get('summary', '')}\n"
        f"Pain Clues: {', '.join((research or {}).get('pain_clues', []))}\n\n"
        f"Saved Prospect Text:\n{(prospect.get('raw_text') or '')[:3000]}"
    )

    try:
        result, model_used, log_id = await gateway.run_structured(
            task="buying_signals",
            system_prompt=load_prompt("signals"),
            user_prompt=user_prompt,
            schema_model=SignalClassificationOutput,
            temperature=0.1,
            think=False,
            model_override=model_override,
        )
        items = [s.model_dump() for s in result.signals]
        return await replace_signals(
            prospect_id=prospect_id,
            product_id=product_id,
            items=items,
            method="llm",
            model=model_used,
            log_id=log_id,
            db_path=db_path,
        )
    except LocalModelUnavailable:
        if not allow_rule_fallback:
            raise
        items = rule_signals(prospect, candidate_signals)
        return await replace_signals(
            prospect_id=prospect_id,
            product_id=product_id,
            items=items,
            method="rule",
            model="rule-based",
            log_id="",
            db_path=db_path,
        )
