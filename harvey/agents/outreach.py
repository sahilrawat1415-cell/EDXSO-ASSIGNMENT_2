"""Workflow 6: Personalised outbound email draft generation (draft-only; never fakes sends)."""

from __future__ import annotations

import os
from pathlib import Path

from harvey.agents.problems import generate_problem_statement
from harvey.db.repository import (
    get_company,
    get_product,
    get_prospect,
    get_prospect_research,
    list_email_drafts,
    list_signals,
    save_email_draft,
)
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.schemas import EmailDraftOutput


async def generate_email_draft(
    gateway: LocalAIGateway,
    prospect_id: str,
    product_id: str,
    model_override: str | None = None,
    db_path: Path | None = None,
) -> dict:
    prospect = await get_prospect(prospect_id, db_path=db_path)
    product = await get_product(product_id, db_path=db_path)
    if not prospect or not product:
        raise ValueError("Prospect or product not found.")

    company = await get_company(product["company_id"], db_path=db_path)
    research = await get_prospect_research(prospect_id, product_id, db_path=db_path)
    signals = await list_signals(prospect_id=prospect_id, product_id=product_id, db_path=db_path)
    existing_drafts = await list_email_drafts(product_id=product_id, db_path=db_path)
    existing = next((d for d in existing_drafts if d["prospect_id"] == prospect_id), None)

    existing_method = (existing or {}).get("method", "")
    problem_stmt = (existing or {}).get("problem_statement", "")
    if not problem_stmt or existing_method == "rule" or problem_stmt.startswith("[Rule-based]"):
        prob_row = await generate_problem_statement(
            gateway=gateway,
            prospect_id=prospect_id,
            product_id=product_id,
            model_override=model_override,
            allow_rule_fallback=False,
            db_path=db_path,
        )
        problem_stmt = prob_row.get("problem_statement", "")

    present = [s for s in signals if s.get("status") == "present"]
    evidence_str = "\n".join(f"- {s['signal_name']}: {s['evidence']}" for s in present[:4])

    user_prompt = (
        f"Seller Company: {company['name'] if company else 'Northstar Revenue Systems'}\n"
        f"Product: {product['name']} ({product['price_band']})\n"
        f"Product Description: {product['description']}\n\n"
        f"Recipient: {prospect['contact_name']} ({prospect['role']}) at {prospect['company_name']}\n"
        f"Location: {prospect['location']} | Industry: {prospect['industry']}\n"
        f"Detected Tech Stack: {', '.join(prospect.get('tech_stack') or []) or 'unknown'}\n"
        f"Research Summary: {(research or {}).get('summary', '')}\n"
        f"Problem Statement: {problem_stmt}\n"
        f"Observed Buying Signals:\n{evidence_str or '(use research summary)'}"
    )

    result, model_used, log_id = await gateway.run_structured(
        task="personalised_email",
        system_prompt=load_prompt("outreach"),
        user_prompt=user_prompt,
        schema_model=EmailDraftOutput,
        temperature=0.65,
        think=os.environ.get("HARVEY_THINK", "0") == "1",
        model_override=model_override,
    )

    return await save_email_draft(
        prospect_id=prospect_id,
        product_id=product_id,
        problem_statement=problem_stmt,
        subject=result.subject,
        body=result.body,
        personalisation_points=result.personalisation_points,
        status="draft",
        method="llm",
        model=model_used,
        log_id=log_id,
        db_path=db_path,
    )
