"""Local product discovery from saved company overview and/or scraped pages."""

from __future__ import annotations

from pathlib import Path

from harvey.db.repository import (
    delete_product,
    get_company,
    list_products,
    upsert_product,
)
from harvey.local_ai.gateway import LocalAIGateway, load_prompt
from harvey.local_ai.schemas import ProductDiscoveryOutput


async def discover_company_products(
    gateway: LocalAIGateway,
    company_id: str | None = None,
    replace_existing: bool = False,
    model_override: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Extract 1-5 products from stored company about_text & raw_pages via local Ollama."""
    company = await get_company(company_id, db_path=db_path)
    if not company:
        raise ValueError("No company configured yet. Save company details first.")

    pages_text = "\n\n".join(
        f"[{p.get('title') or p.get('url') or 'page'}]\n{(p.get('text') or '')[:2200]}"
        for p in (company.get("raw_pages") or [])[:5]
    )
    about_text = (company.get("about_text") or "").strip()
    if not about_text and not pages_text:
        raise ValueError("Add company overview text or scrape the company website before extracting products.")

    user_prompt = (
        f"Company Name: {company['name']}\n"
        f"Website: {company['website']}\n"
        f"About Text:\n{about_text or '(none provided)'}\n\n"
        f"Saved Website Pages:\n{pages_text or '(none stored)'}"
    )

    result, model_used, log_id = await gateway.run_structured(
        task="product_discovery",
        system_prompt=load_prompt("product_discovery"),
        user_prompt=user_prompt,
        schema_model=ProductDiscoveryOutput,
        temperature=0.15,
        think=False,
        model_override=model_override,
    )

    existing = await list_products(company["id"], db_path=db_path)
    if replace_existing:
        for prod in existing:
            await delete_product(prod["id"], db_path=db_path)
        existing_by_name: dict[str, dict] = {}
    else:
        existing_by_name = {p["name"].strip().lower(): p for p in existing}

    saved_products = []
    for item in result.products[:5]:
        clean_name = item.name.strip()
        if not clean_name:
            continue
        matched = existing_by_name.get(clean_name.lower())
        saved = await upsert_product(
            company_id=company["id"],
            name=clean_name,
            description=item.description.strip(),
            price_band=item.price_band.strip(),
            features=[f.strip() for f in item.features if f.strip()][:5],
            product_id=matched["id"] if matched else None,
            db_path=db_path,
        )
        existing_by_name[clean_name.lower()] = saved
        saved_products.append(saved)

    return {
        "company_id": company["id"],
        "products": saved_products,
        "count": len(saved_products),
        "model": model_used,
        "log_id": log_id,
    }
