"""Company configuration & Workflow 1 (Business Profile)."""

from __future__ import annotations

from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from harvey.agents.business_profile import generate_business_profile
from harvey.agents.product_discovery import discover_company_products
from harvey.api._errors import raise_ollama_503
from harvey.db.repository import get_business_profile, get_company, list_icps, upsert_company
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import ExternalHostForbidden, LocalModelUnavailable
from harvey.research.scraper import fetch_seller_site

router = APIRouter(prefix="/api/company", tags=["company"])


class CompanyPayload(BaseModel):
    name: str
    website: str = ""
    about_text: str = ""
    raw_pages: list[dict] | None = None


class CompanyScrapePayload(BaseModel):
    url: str = ""


class ProductDiscoveryPayload(BaseModel):
    scrape_website: bool = False
    url: str = ""
    replace_existing: bool = False


@router.get("")
async def read_company():
    company = await get_company()
    profile = await get_business_profile(company["id"]) if company else None
    return {"company": company, "profile": profile}


@router.post("")
async def save_company(body: CompanyPayload):
    clean_name = body.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Company name cannot be empty.")
    company = await upsert_company(
        name=clean_name,
        website=body.website.strip(),
        about_text=body.about_text.strip(),
        raw_pages=body.raw_pages,
    )
    profile = await get_business_profile(company["id"])
    return {"company": company, "profile": profile}


@router.post("/profile")
async def run_business_profile():
    company = await get_company()
    if not company:
        raise HTTPException(status_code=400, detail="Configure a company first.")
    gw = LocalAIGateway()
    try:
        profile = await generate_business_profile(gw, company_id=company["id"])
        return {"profile": profile}
    except LocalModelUnavailable as exc:
        await raise_ollama_503("business_profile", {"company_id": company["id"]}, exc)
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))


async def _scrape_and_store_company_pages(company: dict, url_override: str = "") -> tuple[dict, str]:
    target = (url_override or company.get("website") or "").strip()
    if not target:
        raise HTTPException(status_code=400, detail="Enter a company website URL first.")
    try:
        scraped = await fetch_seller_site(target)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not scrape {target} (check internet connection or URL): {exc}",
        )
    pages = scraped.get("pages") or [
        {"url": scraped.get("website") or target, "title": scraped.get("title") or "Website", "text": scraped.get("raw_text") or ""}
    ]
    prev_host = urlparse(company.get("website") or "").netloc.lower().removeprefix("www.")
    new_host = urlparse(scraped.get("website") or target).netloc.lower().removeprefix("www.")
    if prev_host and new_host and prev_host != new_host:
        about_text = (scraped.get("raw_text") or "")[:1800]
    else:
        about_text = company.get("about_text") or (scraped.get("raw_text") or "")[:1800]
    updated = await upsert_company(
        company_id=company["id"],
        name=company["name"],
        website=scraped.get("website") or target,
        about_text=about_text,
        raw_pages=pages,
    )
    return updated, scraped.get("source", "bs4-scraper")


@router.post("/scrape")
async def scrape_company_website(body: CompanyScrapePayload):
    company = await get_company()
    if not company:
        raise HTTPException(status_code=400, detail="Save company details first.")
    updated, source = await _scrape_and_store_company_pages(company, url_override=body.url)
    return {
        "company": updated,
        "pages_fetched": len(updated.get("raw_pages") or []),
        "source": source,
    }


@router.post("/discover-products")
async def discover_products_from_company(body: ProductDiscoveryPayload):
    company = await get_company()
    if not company:
        raise HTTPException(status_code=400, detail="Configure a company first.")

    scrape_source = None
    if body.scrape_website:
        company, scrape_source = await _scrape_and_store_company_pages(company, url_override=body.url)

    gw = LocalAIGateway()
    try:
        res = await discover_company_products(
            gw,
            company_id=company["id"],
            replace_existing=body.replace_existing,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except LocalModelUnavailable as exc:
        await raise_ollama_503(
            "product_discovery",
            {"company_id": company["id"], "replace_existing": body.replace_existing},
            exc,
        )
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    icps = {i["product_id"]: i for i in await list_icps()}
    products = [{**p, "icp": icps.get(p["id"])} for p in res["products"]]
    return {
        "company_id": res["company_id"],
        "products": products,
        "count": res["count"],
        "model": res["model"],
        "log_id": res["log_id"],
        "scrape_source": scrape_source,
        "pages_used": len(company.get("raw_pages") or []),
    }
