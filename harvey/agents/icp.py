"""Workflow 2: Product-specific ICP generation + local embedding storage."""

from __future__ import annotations

import os
from pathlib import Path

from harvey.db.repository import get_business_profile, get_company, get_product, save_icp
from harvey.local_ai.embeddings import embed_text, to_blob
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.schemas import ICPOutput


async def generate_product_icp(
    gateway: LocalAIGateway,
    product_id: str,
    model_override: str | None = None,
    db_path: Path | None = None,
) -> dict:
    product = await get_product(product_id, db_path=db_path)
    if not product:
        raise ValueError(f"Product {product_id!r} not found.")

    company = await get_company(product["company_id"], db_path=db_path)
    profile = await get_business_profile(product["company_id"], db_path=db_path)
    profile_block = (
        f"Summary: {profile['summary']}\nValue Props: {', '.join(profile['value_props'])}"
        if profile
        else (company["about_text"] if company else "")
    )

    user_prompt = (
        f"Seller Company: {company['name'] if company else ''}\n"
        f"Business Profile:\n{profile_block}\n\n"
        f"Target Product: {product['name']}\n"
        f"Price Band: {product['price_band']}\n"
        f"Product Description: {product['description']}\n"
        f"Key Features:\n- " + "\n- ".join(product.get("features") or [])
    )

    result, model_used, log_id = await gateway.run_structured(
        task="product_icp",
        system_prompt=load_prompt("icp"),
        user_prompt=user_prompt,
        schema_model=ICPOutput,
        temperature=0.25,
        think=os.environ.get("HARVEY_THINK", "0") == "1",
        model_override=model_override,
    )

    icp_doc = " ".join(
        [product["name"], product["description"]]
        + result.industries
        + result.roles
        + result.pains
        + result.buying_signals
    )
    vec, _ = embed_text(icp_doc, allow_download=False)

    return await save_icp(
        product_id=product_id,
        industries=result.industries,
        company_size=result.company_size,
        roles=result.roles,
        pains=result.pains,
        signals=result.buying_signals,
        disqualifiers=result.disqualifiers,
        embedding=to_blob(vec),
        method="llm",
        model=model_used,
        log_id=log_id,
        db_path=db_path,
    )
