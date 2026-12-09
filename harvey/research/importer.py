"""Offline seed data & CSV/JSON prospect importer (zero AI calls)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import yaml

from harvey.db.repository import (
    list_products,
    upsert_company,
    upsert_product,
    upsert_prospect,
)
from harvey.local_ai.embeddings import embed_text, to_blob
from harvey.paths import CONFIG_DIR, SEED_DIR
from harvey.research.scraper import html_to_clean_text
from harvey.rules.tech_detect import detect_tech


def load_sample_replies(seed_dir: Path | None = None) -> list[dict]:
    path = (seed_dir or SEED_DIR) / "replies.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


async def import_prospect_rows(rows: list[dict], source_label: str = "csv-import", db_path: Path | None = None) -> int:
    count = 0
    for raw_row in rows:
        if not isinstance(raw_row, dict):
            continue
        r = {str(k).strip().lower(): v for k, v in raw_row.items() if k is not None}
        raw_domain = str(r.get("domain") or "").strip().lower()
        raw_domain = raw_domain.removeprefix("https://").removeprefix("http://").split("/")[0].removeprefix("www.")
        company_name = str(r.get("company_name") or "").strip()
        if not raw_domain and company_name:
            raw_domain = company_name.lower().replace(" ", "") + ".example"
        if not raw_domain:
            continue
        raw_html = str(r.get("raw_html") or "")
        raw_text = str(r.get("raw_text") or "")
        if raw_html and not raw_text:
            _, raw_text = html_to_clean_text(raw_html)
        tech = r.get("tech_stack")
        if isinstance(tech, str):
            tech = [t.strip() for t in tech.split(",") if t.strip()]
        elif isinstance(tech, list):
            tech = [str(t).strip() for t in tech if str(t).strip()]
        if not tech and raw_html:
            tech = detect_tech(raw_html)

        industry = str(r.get("industry") or "").strip()
        size = str(r.get("size") or "").strip()
        location = str(r.get("location") or "").strip()
        contact_name = str(r.get("contact_name") or "").strip()
        role = str(r.get("role") or "").strip()
        email = str(r.get("email") or "").strip()
        website = str(r.get("website") or "").strip() or f"https://{raw_domain}"
        if not website.startswith(("http://", "https://")):
            website = f"https://{website}"

        doc = f"{company_name} {industry} {role} {raw_text[:1500]}"
        vec, _ = embed_text(doc, allow_download=False)

        await upsert_prospect(
            company_name=company_name or raw_domain,
            domain=raw_domain,
            website=website,
            industry=industry,
            size=size,
            location=location,
            contact_name=contact_name,
            role=role,
            email=email,
            source=str(r.get("source") or "").strip() or source_label,
            raw_html=raw_html,
            raw_text=raw_text,
            tech_stack=tech or [],
            embedding=to_blob(vec),
            db_path=db_path,
        )
        count += 1
    return count


async def import_prospects_csv_text(csv_text: str, source_label: str = "csv-upload", db_path: Path | None = None) -> int:
    reader = csv.DictReader(io.StringIO(csv_text))
    return await import_prospect_rows(list(reader), source_label=source_label, db_path=db_path)


async def load_seed_dataset(
    db_path: Path | None = None,
    config_path: Path | None = None,
    seed_dir: Path | None = None,
) -> dict:
    """Load the offline sample company, multi-product catalog, and seed prospects into SQLite."""
    cfg_file = config_path or (CONFIG_DIR / "sample_company.yaml")
    s_dir = seed_dir or SEED_DIR
    cfg = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))

    comp_cfg = cfg["company"]
    raw_pages = []
    for rel in comp_cfg.get("pages", []):
        p_path = s_dir / rel
        if p_path.exists():
            html = p_path.read_text(encoding="utf-8")
            title, text = html_to_clean_text(html)
            raw_pages.append({"path": rel, "title": title, "text": text})

    company = await upsert_company(
        name=comp_cfg["name"],
        website=comp_cfg.get("website", ""),
        about_text=comp_cfg.get("about_text", "").strip(),
        raw_pages=raw_pages,
        db_path=db_path,
    )

    existing_products = {p["name"]: p for p in await list_products(company["id"], db_path=db_path)}
    products_loaded = []
    for prod in cfg.get("products", []):
        existing = existing_products.get(prod["name"])
        saved = await upsert_product(
            company_id=company["id"],
            name=prod["name"],
            description=prod.get("description", "").strip(),
            price_band=prod.get("price_band", ""),
            features=prod.get("features", []),
            product_id=existing["id"] if existing else None,
            db_path=db_path,
        )
        products_loaded.append(saved)

    csv_path = s_dir / "prospects.csv"
    prospects_count = 0
    if csv_path.exists():
        prospects_count = await import_prospects_csv_text(
            csv_path.read_text(encoding="utf-8"),
            source_label="seed-offline",
            db_path=db_path,
        )

    return {
        "company": company["name"],
        "products_loaded": len(products_loaded),
        "prospects_loaded": prospects_count,
        "sample_replies_available": len(load_sample_replies(s_dir)),
    }
