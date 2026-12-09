"""Workflow 5: Prospect-specific problem statement generation."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import (
    get_product,
    get_prospect,
    get_prospect_research,
    list_signals,
    save_email_draft,
)
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.ollama_client import LocalModelUnavailable
from harvey.local_ai.schemas import ProblemStatementOutput
from harvey.rules.fallbacks import rule_problem_statement


async def generate_problem_statement(
    gateway: LocalAIGateway,
    prospect_id: str,
    product_id: str,
    model_override: str | None = None,
    allow_rule_fallback: bool = False,
    db_path: Path | None = None,
) -> dict:
    prospect = await get_prospect(prospect_id, db_path=db_path)
    product = await get_product(product_id, db_path=db_path)
    if not prospect or not product:
        raise ValueError("Prospect or product not found.")

    research = await get_prospect_research(prospect_id, product_id, db_path=db_path)
    signals = await list_signals(prospect_id=prospect_id, product_id=product_id, db_path=db_path)
    present_signals = [s for s in signals if s.get("status") == "present"]

    sig_lines = "\n".join(
        f"- {s['signal_name']} (conf {s['confidence']}): {s['evidence']}"
        for s in present_signals
    ) or "(no strong signals present yet; use research summary)"

    user_prompt = (
        f"Product: {product['name']} ({product['price_band']})\n"
        f"Product Description: {product['description']}\n\n"
        f"Prospect: {prospect['company_name']} — {prospect['contact_name']} ({prospect['role']})\n"
        f"Research Summary: {(research or {}).get('summary', prospect.get('raw_text', '')[:500])}\n"
        f"Present Buying Signals:\n{sig_lines}"
    )

    try:
        result, model_used, log_id = await gateway.run_structured(
            task="problem_statement",
            system_prompt=load_prompt("problems"),
            user_prompt=user_prompt,
            schema_model=ProblemStatementOutput,
            temperature=0.25,
            think=False,
            model_override=model_override,
        )
        return await save_email_draft(
            prospect_id=prospect_id,
            product_id=product_id,
            problem_statement=result.problem_statement,
            status="problem_ready",
            method="llm",
            model=model_used,
            log_id=log_id,
            db_path=db_path,
        )
    except LocalModelUnavailable:
        if not allow_rule_fallback:
            raise
        stmt = rule_problem_statement(prospect, product, signals)
        return await save_email_draft(
            prospect_id=prospect_id,
            product_id=product_id,
            problem_statement=stmt,
            status="rule_problem_only",
            method="rule",
            model="rule-based",
            log_id="",
            db_path=db_path,
        )
