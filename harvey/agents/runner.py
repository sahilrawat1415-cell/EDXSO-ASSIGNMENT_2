"""Orchestrator for running the full multi-product pipeline or individual queued tasks."""

from __future__ import annotations

from pathlib import Path

from harvey.agents.business_profile import generate_business_profile
from harvey.agents.icp import generate_product_icp
from harvey.agents.outreach import generate_email_draft
from harvey.agents.problems import generate_problem_statement
from harvey.agents.product_discovery import discover_company_products
from harvey.agents.replies import classify_reply
from harvey.agents.research import research_prospect
from harvey.agents.scoring import score_prospect
from harvey.agents.signals import classify_signals
from harvey.db.repository import (
    get_company,
    list_icps,
    list_pipeline_scores,
    list_products,
    list_prospects,
)
from harvey.local_ai.gateway import LocalAIGateway
from harvey.research.importer import load_sample_replies


async def execute_queued_task(
    gateway: LocalAIGateway,
    task_type: str,
    payload: dict,
    db_path: Path | None = None,
) -> dict:
    """Dispatch one queued AI task from `task_queue`."""
    if task_type == "business_profile":
        res = await generate_business_profile(gateway, company_id=payload.get("company_id"), db_path=db_path)
        return {"company_id": res["company_id"]}
    if task_type == "product_discovery":
        res = await discover_company_products(
            gateway,
            company_id=payload.get("company_id"),
            replace_existing=bool(payload.get("replace_existing", False)),
            db_path=db_path,
        )
        return {"company_id": res["company_id"], "count": res["count"]}
    if task_type == "product_icp":
        res = await generate_product_icp(gateway, product_id=payload["product_id"], db_path=db_path)
        return {"product_id": res["product_id"]}
    if task_type == "prospect_research":
        res = await research_prospect(gateway, prospect_id=payload["prospect_id"], product_id=payload["product_id"], db_path=db_path)
        return {"id": res["id"]}
    if task_type == "buying_signals":
        rows = await classify_signals(gateway, prospect_id=payload["prospect_id"], product_id=payload["product_id"], db_path=db_path)
        return {"signals": len(rows)}
    if task_type == "problem_statement":
        res = await generate_problem_statement(gateway, prospect_id=payload["prospect_id"], product_id=payload["product_id"], db_path=db_path)
        return {"draft_id": res.get("id", "")}
    if task_type == "prospect_scoring":
        res = await score_prospect(gateway, prospect_id=payload["prospect_id"], product_id=payload["product_id"], db_path=db_path)
        return {"score_id": res.get("id", ""), "total": res.get("total_score", 0)}
    if task_type == "personalised_email":
        res = await generate_email_draft(gateway, prospect_id=payload["prospect_id"], product_id=payload["product_id"], db_path=db_path)
        return {"draft_id": res.get("id", "")}
    if task_type == "reply_classification":
        res = await classify_reply(
            gateway,
            text=payload["text"],
            prospect_name=payload.get("prospect_name", ""),
            company_name=payload.get("company_name", ""),
            sender_email=payload.get("sender_email", ""),
            prospect_id=payload.get("prospect_id", ""),
            reply_id=payload.get("reply_id"),
            db_path=db_path,
        )
        return {"reply_id": res["id"], "label": res["label"]}
    if task_type == "full_pipeline":
        return await run_full_pipeline(
            gateway,
            prospect_limit=payload.get("prospect_limit"),
            email_limit=payload.get("email_limit", 5),
            reply_limit=payload.get("reply_limit", 6),
            prospect_ids=payload.get("prospect_ids"),
            product_ids=payload.get("product_ids"),
            db_path=db_path,
        )
    raise ValueError(f"Unknown queued task_type: {task_type!r}")


async def run_full_pipeline(
    gateway: LocalAIGateway,
    prospect_limit: int | None = None,
    email_limit: int = 5,
    reply_limit: int = 6,
    prospect_ids: list[str] | None = None,
    product_ids: list[str] | None = None,
    db_path: Path | None = None,
) -> dict:
    """Run all 8 offline/local AI workflows end-to-end."""
    company = await get_company(db_path=db_path)
    if not company:
        raise ValueError("No company configured. Load seed data or save a company first.")

    # 1. Business profile
    profile = await generate_business_profile(gateway, company_id=company["id"], db_path=db_path)

    # 2. Product-specific ICPs
    all_products = await list_products(company["id"], db_path=db_path)
    products = [p for p in all_products if not product_ids or p["id"] in product_ids]
    existing_icps = {i["product_id"]: i for i in await list_icps(db_path=db_path)}
    icps_generated = 0
    for prod in products:
        if prod["id"] not in existing_icps or product_ids is not None:
            await generate_product_icp(gateway, prod["id"], db_path=db_path)
            icps_generated += 1

    # 3-4-7. Per (prospect, product): research -> buying signals -> hybrid score
    all_prospects = await list_prospects(db_path=db_path)
    prospects = [p for p in all_prospects if not prospect_ids or p["id"] in prospect_ids]
    if prospect_limit and prospect_limit > 0:
        prospects = prospects[:prospect_limit]

    researched = 0
    signals_count = 0
    scored = 0
    for prospect in prospects:
        for prod in products:
            await research_prospect(gateway, prospect["id"], prod["id"], db_path=db_path)
            researched += 1
            sigs = await classify_signals(gateway, prospect["id"], prod["id"], db_path=db_path)
            signals_count += len(sigs)
            await score_prospect(gateway, prospect["id"], prod["id"], db_path=db_path)
            scored += 1

    # 5-6. Problem statements & personalised emails for top best-fit prospects (one best product per prospect)
    best_ranked = await list_pipeline_scores(best_per_prospect=True, db_path=db_path)
    target_ids = {p["id"] for p in prospects}
    target_prod_ids = {p["id"] for p in products}
    filtered_best = [
        row for row in best_ranked if row["prospect_id"] in target_ids and row["product_id"] in target_prod_ids
    ][:email_limit]

    problems_generated = 0
    emails_generated = 0
    for row in filtered_best:
        await generate_problem_statement(gateway, row["prospect_id"], row["product_id"], db_path=db_path)
        problems_generated += 1
        await generate_email_draft(gateway, row["prospect_id"], row["product_id"], db_path=db_path)
        emails_generated += 1

    # 8. Sample replies classification (if seed replies exist and reply_limit > 0)
    replies_classified = 0
    if reply_limit and reply_limit > 0:
        sample_replies = load_sample_replies()[:reply_limit]
        for sr in sample_replies:
            await classify_reply(
                gateway,
                text=sr["text"],
                prospect_name=sr.get("prospect_name", ""),
                company_name=sr.get("company_name", ""),
                sender_email=sr.get("sender_email", ""),
                reply_id=sr.get("id"),
                db_path=db_path,
            )
            replies_classified += 1

    return {
        "company_id": company["id"],
        "profile_id": profile["id"],
        "products_processed": len(products),
        "icps_generated": icps_generated,
        "prospects_processed": len(prospects),
        "research_rows": researched,
        "signals_classified": signals_count,
        "scores_computed": scored,
        "problems_generated": problems_generated,
        "emails_generated": emails_generated,
        "replies_classified": replies_classified,
    }
