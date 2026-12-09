"""Workflow 7: Hybrid prospect scoring (Sentence Transformers + signals + bounded LLM calibration)."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import (
    get_icp,
    get_product,
    get_prospect,
    get_prospect_research,
    list_signals,
    save_score,
)
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.ollama_client import LocalModelUnavailable
from harvey.local_ai.schemas import ScoringAdjustmentOutput
from harvey.rules.fallbacks import compute_formula_score


async def score_prospect(
    gateway: LocalAIGateway,
    prospect_id: str,
    product_id: str,
    model_override: str | None = None,
    allow_rule_fallback: bool = False,
    db_path: Path | None = None,
) -> dict:
    prospect = await get_prospect(prospect_id, include_embedding=True, db_path=db_path)
    product = await get_product(product_id, db_path=db_path)
    if not prospect or not product:
        raise ValueError("Prospect or product not found.")

    icp = await get_icp(product_id, include_embedding=True, db_path=db_path) or {
        "industries": [],
        "company_size": "",
        "roles": [],
        "pains": [],
        "signals": [],
        "disqualifiers": [],
        "embedding": None,
    }
    signals = await list_signals(prospect_id=prospect_id, product_id=product_id, db_path=db_path)
    research = await get_prospect_research(prospect_id, product_id, db_path=db_path)

    formula = compute_formula_score(
        prospect=prospect,
        icp=icp,
        signals=signals,
        prospect_blob=prospect.get("embedding"),
        icp_blob=icp.get("embedding"),
    )

    present = [s for s in signals if s.get("status") == "present"]
    user_prompt = (
        f"Product: {product['name']}\n"
        f"ICP Target Industries: {', '.join(icp.get('industries', []))}\n"
        f"ICP Size: {icp.get('company_size', '')}\n"
        f"ICP Disqualifiers: {', '.join(icp.get('disqualifiers', []))}\n\n"
        f"Prospect: {prospect['company_name']} ({prospect['industry']}, {prospect['size']}, contact={prospect['role']})\n"
        f"Research Summary: {(research or {}).get('summary', '')}\n"
        f"Present Signals ({len(present)}): " + "; ".join(f"{s['signal_name']} ({s['confidence']})" for s in present) + "\n\n"
        f"Formula Breakdown:\n"
        f"- Fit Score: {formula['fit_score']} / 50 (cosine={formula['sim']} via {formula['sim_method']})\n"
        f"- Intent Score: {formula['intent_score']} / 50\n"
        f"- Formula Total: {formula['formula_score']} / 100 (provisional tier {formula['tier']})"
    )

    try:
        result, model_used, log_id = await gateway.run_structured(
            task="prospect_scoring",
            system_prompt=load_prompt("scoring"),
            user_prompt=user_prompt,
            schema_model=ScoringAdjustmentOutput,
            temperature=0.1,
            think=False,
            model_override=model_override,
        )
        adj = max(-10.0, min(10.0, float(result.adjustment)))
        total = round(max(0.0, min(100.0, formula["formula_score"] + adj)), 1)
        tier = "A" if total >= 70.0 else ("B" if total >= 45.0 else "C")
        return await save_score(
            prospect_id=prospect_id,
            product_id=product_id,
            fit_score=formula["fit_score"],
            intent_score=formula["intent_score"],
            formula_score=formula["formula_score"],
            llm_adjustment=round(adj, 1),
            total_score=total,
            tier=tier,
            rationale=result.rationale,
            method="llm",
            model=model_used,
            log_id=log_id,
            db_path=db_path,
        )
    except LocalModelUnavailable:
        if not allow_rule_fallback:
            raise
        rationale = (
            f"[Rule-based formula score] Fit {formula['fit_score']}/50 "
            f"(sim={formula['sim']} via {formula['sim_method']}) + "
            f"Intent {formula['intent_score']}/50 ({formula['present_count']} present signals)."
        )
        return await save_score(
            prospect_id=prospect_id,
            product_id=product_id,
            fit_score=formula["fit_score"],
            intent_score=formula["intent_score"],
            formula_score=formula["formula_score"],
            llm_adjustment=0.0,
            total_score=formula["total_score"],
            tier=formula["tier"],
            rationale=rationale,
            method="rule",
            model="rule-based",
            log_id="",
            db_path=db_path,
        )
