"""Multi-product catalog & Workflow 2 (Product-specific ICP)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from harvey.agents.icp import generate_product_icp
from harvey.api._errors import raise_ollama_503
from harvey.db.repository import (
    delete_product,
    get_company,
    get_icp,
    get_product,
    list_icps,
    list_products,
    save_icp,
    upsert_product,
)
from harvey.local_ai.embeddings import embed_text, to_blob
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import ExternalHostForbidden, LocalModelUnavailable

router = APIRouter(prefix="/api/products", tags=["products"])


class ProductPayload(BaseModel):
    id: str | None = None
    name: str
    description: str = ""
    price_band: str = ""
    features: list[str] = Field(default_factory=list)


class ManualICPPayload(BaseModel):
    industries: list[str] = Field(default_factory=list)
    company_size: str = ""
    roles: list[str] = Field(default_factory=list)
    pains: list[str] = Field(default_factory=list)
    signals: list[str] = Field(default_factory=list)
    disqualifiers: list[str] = Field(default_factory=list)


@router.get("")
async def read_products():
    products = await list_products()
    icps = {i["product_id"]: i for i in await list_icps()}
    return {"products": [{**p, "icp": icps.get(p["id"])} for p in products]}


@router.post("")
async def create_or_update_product(body: ProductPayload):
    company = await get_company()
    if not company:
        raise HTTPException(status_code=400, detail="Save company details before adding products.")
    clean_name = body.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Product name cannot be empty.")
    prod = await upsert_product(
        company_id=company["id"],
        name=clean_name,
        description=body.description.strip(),
        price_band=body.price_band.strip(),
        features=[f.strip() for f in body.features if f.strip()],
        product_id=body.id,
    )
    icp = await get_icp(prod["id"])
    return {"product": {**prod, "icp": icp}}


@router.delete("/{product_id}")
async def remove_product(product_id: str):
    ok = await delete_product(product_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Product not found.")
    return {"deleted": True, "product_id": product_id}


@router.post("/{product_id}/icp")
async def run_product_icp(product_id: str):
    product = await get_product(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    gw = LocalAIGateway()
    try:
        icp = await generate_product_icp(gw, product_id=product_id)
        return {"icp": icp}
    except LocalModelUnavailable as exc:
        await raise_ollama_503("product_icp", {"product_id": product_id}, exc)
    except ExternalHostForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.put("/{product_id}/icp")
async def update_icp_manually(product_id: str, body: ManualICPPayload):
    product = await get_product(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    doc = " ".join([product["name"], product["description"]] + body.industries + body.roles + body.pains + body.signals)
    vec, _ = embed_text(doc, allow_download=False)
    icp = await save_icp(
        product_id=product_id,
        industries=body.industries,
        company_size=body.company_size,
        roles=body.roles,
        pains=body.pains,
        signals=body.signals,
        disqualifiers=body.disqualifiers,
        embedding=to_blob(vec),
        method="manual",
        model="human-edited",
        log_id="",
    )
    return {"icp": icp}
