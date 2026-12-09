"""Prospect import, seed loading, inspection, and isolated public-web scraping."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from harvey.db.repository import (
    get_prospect,
    list_email_drafts,
    list_pipeline_scores,
    list_prospect_research,
    list_prospects,
    list_signals,
    upsert_prospect,
)
from harvey.local_ai.embeddings import embed_text, to_blob
from harvey.research.importer import (
    import_prospect_rows,
    import_prospects_csv_text,
    load_seed_dataset,
)
from harvey.research.playwright_fetch import fetch_public_site_playwright
from harvey.research.scraper import fetch_public_site_bs4
from harvey.research.scrapy_spider import crawl_public_site_scrapy

router = APIRouter(prefix="/api/prospects", tags=["prospects"])


class ProspectImportPayload(BaseModel):
    csv_text: str | None = None
    rows: list[dict] | None = None


class ScrapePayload(BaseModel):
    url: str
    company_name: str = ""
    industry: str = ""
    size: str = ""
    location: str = ""
    contact_name: str = ""
    role: str = ""
    email: str = ""
    method: Literal["bs4", "scrapy", "playwright"] = "bs4"


@router.get("")
async def read_prospects():
    rows = await list_prospects()
    return {"prospects": rows, "count": len(rows)}


@router.get("/{prospect_id}")
async def read_prospect_detail(prospect_id: str):
    prospect = await get_prospect(prospect_id)
    if not prospect:
        raise HTTPException(status_code=404, detail="Prospect not found.")
    research = [r for r in await list_prospect_research() if r["prospect_id"] == prospect_id]
    signals = await list_signals(prospect_id=prospect_id)
    scores = [s for s in await list_pipeline_scores(best_per_prospect=False) if s["prospect_id"] == prospect_id]
    drafts = [d for d in await list_email_drafts() if d["prospect_id"] == prospect_id]
    return {
        "prospect": prospect,
        "research": research,
        "signals": signals,
        "scores": scores,
        "drafts": drafts,
    }


@router.post("/seed")
async def seed_offline_demo():
    summary = await load_seed_dataset()
    return {"seeded": True, **summary}


@router.post("/import")
async def import_prospects(body: ProspectImportPayload):
    if body.csv_text:
        count = await import_prospects_csv_text(body.csv_text, source_label="csv-upload")
    elif body.rows:
        count = await import_prospect_rows(body.rows, source_label="json-upload")
    else:
        raise HTTPException(status_code=400, detail="Provide either csv_text or rows.")
    return {"imported": count}


@router.post("/scrape")
async def scrape_public_prospect(body: ScrapePayload):
    """Online-only public site fetcher (Scrapy / BeautifulSoup / Playwright); zero LLM calls."""
    try:
        if body.method == "scrapy":
            scraped = await crawl_public_site_scrapy(body.url)
        elif body.method == "playwright":
            scraped = await fetch_public_site_playwright(body.url)
        else:
            scraped = await fetch_public_site_bs4(body.url)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Public web research ({body.method}) failed — check internet connectivity or target URL: {exc}",
        )

    company_name = body.company_name.strip() or scraped.get("title") or scraped["domain"]
    doc = f"{company_name} {body.industry} {body.role} {scraped.get('raw_text', '')[:1500]}"
    vec, _ = embed_text(doc, allow_download=False)
    saved = await upsert_prospect(
        company_name=company_name,
        domain=scraped["domain"],
        website=scraped["website"],
        industry=body.industry,
        size=body.size,
        location=body.location,
        contact_name=body.contact_name,
        role=body.role,
        email=body.email,
        source=scraped["source"],
        raw_html=scraped["raw_html"],
        raw_text=scraped["raw_text"],
        tech_stack=scraped["tech_stack"],
        embedding=to_blob(vec),
    )
    return {"prospect": saved, "method": scraped["source"]}
