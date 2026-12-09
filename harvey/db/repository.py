"""Async SQLite repository operations for Harvey Local."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from harvey.db.session import get_db


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _jload(raw: str | None, default: Any):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


# ── Company & Business Profile ──────────────────────────────────────────────

async def upsert_company(
    name: str,
    website: str = "",
    about_text: str = "",
    raw_pages: list[dict] | None = None,
    company_id: str | None = None,
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    async with get_db(db_path) as db:
        if not company_id:
            async with db.execute("SELECT id, raw_pages_json FROM company ORDER BY created_at ASC LIMIT 1") as cur:
                row = await cur.fetchone()
                company_id = row["id"] if row else new_id()
                existing_pages_json = row["raw_pages_json"] if row else "[]"
        else:
            async with db.execute("SELECT raw_pages_json FROM company WHERE id = ?", (company_id,)) as cur:
                row = await cur.fetchone()
                existing_pages_json = row["raw_pages_json"] if row else "[]"
        pages_json = existing_pages_json if raw_pages is None else json.dumps(raw_pages)
        await db.execute(
            """
            INSERT INTO company (id, name, website, about_text, raw_pages_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                website = excluded.website,
                about_text = excluded.about_text,
                raw_pages_json = excluded.raw_pages_json,
                updated_at = excluded.updated_at
            """,
            (company_id, name, website, about_text, pages_json, now, now),
        )
        await db.commit()
    return await get_company(company_id, db_path=db_path)


async def get_company(company_id: str | None = None, db_path: Path | None = None) -> dict | None:
    async with get_db(db_path) as db:
        if company_id:
            sql = "SELECT * FROM company WHERE id = ?"
            params = (company_id,)
        else:
            sql = "SELECT * FROM company ORDER BY created_at ASC LIMIT 1"
            params = ()
        async with db.execute(sql, params) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["raw_pages"] = _jload(d.pop("raw_pages_json", "[]"), [])
            return d


async def save_business_profile(
    company_id: str,
    summary: str,
    value_props: list[str],
    target_industries: list[str],
    differentiators: list[str],
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    pid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO business_profile (
                id, company_id, summary, value_props_json, target_industries_json,
                differentiators_json, method, model, log_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(company_id) DO UPDATE SET
                summary = excluded.summary,
                value_props_json = excluded.value_props_json,
                target_industries_json = excluded.target_industries_json,
                differentiators_json = excluded.differentiators_json,
                method = excluded.method,
                model = excluded.model,
                log_id = excluded.log_id,
                updated_at = excluded.updated_at
            """,
            (
                pid,
                company_id,
                summary,
                json.dumps(value_props),
                json.dumps(target_industries),
                json.dumps(differentiators),
                method,
                model,
                log_id,
                now,
                now,
            ),
        )
        await db.commit()
    return await get_business_profile(company_id, db_path=db_path)


async def get_business_profile(company_id: str, db_path: Path | None = None) -> dict | None:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM business_profile WHERE company_id = ?", (company_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["value_props"] = _jload(d.pop("value_props_json", "[]"), [])
            d["target_industries"] = _jload(d.pop("target_industries_json", "[]"), [])
            d["differentiators"] = _jload(d.pop("differentiators_json", "[]"), [])
            return d


# ── Products & ICPs ─────────────────────────────────────────────────────────

async def upsert_product(
    company_id: str,
    name: str,
    description: str = "",
    price_band: str = "",
    features: list[str] | None = None,
    product_id: str | None = None,
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    pid = product_id or new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO product (id, company_id, name, description, price_band, features_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                description = excluded.description,
                price_band = excluded.price_band,
                features_json = excluded.features_json,
                updated_at = excluded.updated_at
            """,
            (pid, company_id, name, description, price_band, json.dumps(features or []), now, now),
        )
        await db.commit()
    return await get_product(pid, db_path=db_path)


async def list_products(company_id: str | None = None, db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        if company_id:
            sql = "SELECT * FROM product WHERE company_id = ? ORDER BY created_at ASC"
            params = (company_id,)
        else:
            sql = "SELECT * FROM product ORDER BY created_at ASC"
            params = ()
        async with db.execute(sql, params) as cur:
            rows = await cur.fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["features"] = _jload(d.pop("features_json", "[]"), [])
                out.append(d)
            return out


async def get_product(product_id: str, db_path: Path | None = None) -> dict | None:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM product WHERE id = ?", (product_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["features"] = _jload(d.pop("features_json", "[]"), [])
            return d


async def delete_product(product_id: str, db_path: Path | None = None) -> bool:
    async with get_db(db_path) as db:
        cur = await db.execute("DELETE FROM product WHERE id = ?", (product_id,))
        await db.commit()
        return cur.rowcount > 0


async def save_icp(
    product_id: str,
    industries: list[str],
    company_size: str,
    roles: list[str],
    pains: list[str],
    signals: list[str],
    disqualifiers: list[str],
    embedding: bytes | None = None,
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    iid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO icp (
                id, product_id, industries_json, company_size, roles_json,
                pains_json, signals_json, disqualifiers_json, embedding,
                method, model, log_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(product_id) DO UPDATE SET
                industries_json = excluded.industries_json,
                company_size = excluded.company_size,
                roles_json = excluded.roles_json,
                pains_json = excluded.pains_json,
                signals_json = excluded.signals_json,
                disqualifiers_json = excluded.disqualifiers_json,
                embedding = COALESCE(excluded.embedding, icp.embedding),
                method = excluded.method,
                model = excluded.model,
                log_id = excluded.log_id,
                updated_at = excluded.updated_at
            """,
            (
                iid,
                product_id,
                json.dumps(industries),
                company_size,
                json.dumps(roles),
                json.dumps(pains),
                json.dumps(signals),
                json.dumps(disqualifiers),
                embedding,
                method,
                model,
                log_id,
                now,
                now,
            ),
        )
        await db.commit()
    return await get_icp(product_id, db_path=db_path)


def _decode_icp(row: aiosqlite.Row) -> dict:
    d = dict(row)
    d["industries"] = _jload(d.pop("industries_json", "[]"), [])
    d["roles"] = _jload(d.pop("roles_json", "[]"), [])
    d["pains"] = _jload(d.pop("pains_json", "[]"), [])
    d["signals"] = _jload(d.pop("signals_json", "[]"), [])
    d["disqualifiers"] = _jload(d.pop("disqualifiers_json", "[]"), [])
    d["has_embedding"] = bool(d.get("embedding"))
    return d


async def get_icp(product_id: str, include_embedding: bool = False, db_path: Path | None = None) -> dict | None:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM icp WHERE product_id = ?", (product_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            d = _decode_icp(row)
            if not include_embedding:
                d.pop("embedding", None)
            return d


async def list_icps(db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM icp ORDER BY updated_at DESC") as cur:
            rows = await cur.fetchall()
            out = []
            for r in rows:
                d = _decode_icp(r)
                d.pop("embedding", None)
                out.append(d)
            return out


# ── Prospects ───────────────────────────────────────────────────────────────

async def upsert_prospect(
    company_name: str,
    domain: str,
    website: str = "",
    industry: str = "",
    size: str = "",
    location: str = "",
    contact_name: str = "",
    role: str = "",
    email: str = "",
    source: str = "manual",
    raw_html: str = "",
    raw_text: str = "",
    tech_stack: list[str] | None = None,
    embedding: bytes | None = None,
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    norm_domain = domain.strip().lower()
    pid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO prospect (
                id, company_name, domain, website, industry, size, location,
                contact_name, role, email, source, raw_html, raw_text,
                tech_stack_json, embedding, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(domain) DO UPDATE SET
                company_name = excluded.company_name,
                website = excluded.website,
                industry = CASE WHEN excluded.industry != '' THEN excluded.industry ELSE prospect.industry END,
                size = CASE WHEN excluded.size != '' THEN excluded.size ELSE prospect.size END,
                location = CASE WHEN excluded.location != '' THEN excluded.location ELSE prospect.location END,
                contact_name = CASE WHEN excluded.contact_name != '' THEN excluded.contact_name ELSE prospect.contact_name END,
                role = CASE WHEN excluded.role != '' THEN excluded.role ELSE prospect.role END,
                email = CASE WHEN excluded.email != '' THEN excluded.email ELSE prospect.email END,
                source = excluded.source,
                raw_html = CASE WHEN excluded.raw_html != '' THEN excluded.raw_html ELSE prospect.raw_html END,
                raw_text = CASE WHEN excluded.raw_text != '' THEN excluded.raw_text ELSE prospect.raw_text END,
                tech_stack_json = CASE WHEN excluded.tech_stack_json != '[]' THEN excluded.tech_stack_json ELSE prospect.tech_stack_json END,
                embedding = COALESCE(excluded.embedding, prospect.embedding),
                updated_at = excluded.updated_at
            """,
            (
                pid,
                company_name,
                norm_domain,
                website,
                industry,
                size,
                location,
                contact_name,
                role,
                email,
                source,
                raw_html,
                raw_text,
                json.dumps(tech_stack or []),
                embedding,
                now,
                now,
            ),
        )
        await db.commit()
        async with db.execute("SELECT * FROM prospect WHERE domain = ?", (norm_domain,)) as cur:
            row = await cur.fetchone()
            return _decode_prospect(row, include_embedding=False)


def _decode_prospect(row: Any, include_embedding: bool = False) -> dict:
    d = dict(row)
    d["tech_stack"] = _jload(d.pop("tech_stack_json", "[]"), [])
    d["has_embedding"] = bool(d.get("embedding"))
    if not include_embedding:
        d.pop("embedding", None)
    return d


async def list_prospects(include_embedding: bool = False, db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM prospect ORDER BY company_name ASC") as cur:
            rows = await cur.fetchall()
            return [_decode_prospect(r, include_embedding=include_embedding) for r in rows]


async def get_prospect(prospect_id: str, include_embedding: bool = False, db_path: Path | None = None) -> dict | None:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM prospect WHERE id = ?", (prospect_id,)) as cur:
            row = await cur.fetchone()
            return _decode_prospect(row, include_embedding=include_embedding) if row else None


async def update_prospect_embedding(prospect_id: str, embedding: bytes, db_path: Path | None = None) -> None:
    async with get_db(db_path) as db:
        await db.execute("UPDATE prospect SET embedding = ?, updated_at = ? WHERE id = ?", (embedding, utcnow_iso(), prospect_id))
        await db.commit()


# ── Research, Signals, Scoring, Outreach ────────────────────────────────────

async def save_prospect_research(
    prospect_id: str,
    product_id: str,
    summary: str,
    tech_hints: list[str],
    news: list[str],
    pain_clues: list[str],
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    rid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO prospect_research (
                id, prospect_id, product_id, summary, tech_hints_json,
                news_json, pain_clues_json, method, model, log_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(prospect_id, product_id) DO UPDATE SET
                summary = excluded.summary,
                tech_hints_json = excluded.tech_hints_json,
                news_json = excluded.news_json,
                pain_clues_json = excluded.pain_clues_json,
                method = excluded.method,
                model = excluded.model,
                log_id = excluded.log_id,
                created_at = excluded.created_at
            """,
            (
                rid,
                prospect_id,
                product_id,
                summary,
                json.dumps(tech_hints),
                json.dumps(news),
                json.dumps(pain_clues),
                method,
                model,
                log_id,
                now,
            ),
        )
        await db.commit()
    return await get_prospect_research(prospect_id, product_id, db_path=db_path)


async def get_prospect_research(prospect_id: str, product_id: str, db_path: Path | None = None) -> dict | None:
    async with get_db(db_path) as db:
        async with db.execute(
            "SELECT * FROM prospect_research WHERE prospect_id = ? AND product_id = ?",
            (prospect_id, product_id),
        ) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["tech_hints"] = _jload(d.pop("tech_hints_json", "[]"), [])
            d["news"] = _jload(d.pop("news_json", "[]"), [])
            d["pain_clues"] = _jload(d.pop("pain_clues_json", "[]"), [])
            return d


async def list_prospect_research(product_id: str | None = None, db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        if product_id:
            sql = "SELECT * FROM prospect_research WHERE product_id = ? ORDER BY created_at DESC"
            params = (product_id,)
        else:
            sql = "SELECT * FROM prospect_research ORDER BY created_at DESC"
            params = ()
        async with db.execute(sql, params) as cur:
            rows = await cur.fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["tech_hints"] = _jload(d.pop("tech_hints_json", "[]"), [])
                d["news"] = _jload(d.pop("news_json", "[]"), [])
                d["pain_clues"] = _jload(d.pop("pain_clues_json", "[]"), [])
                out.append(d)
            return out


async def replace_signals(
    prospect_id: str,
    product_id: str,
    items: list[dict],
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    db_path: Path | None = None,
) -> list[dict]:
    now = utcnow_iso()
    async with get_db(db_path) as db:
        await db.execute(
            "DELETE FROM signal WHERE prospect_id = ? AND product_id = ?",
            (prospect_id, product_id),
        )
        for it in items:
            await db.execute(
                """
                INSERT INTO signal (
                    id, prospect_id, product_id, signal_name, status, evidence,
                    confidence, method, model, log_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    prospect_id,
                    product_id,
                    it["signal_name"],
                    it["status"],
                    it.get("evidence", ""),
                    float(it.get("confidence", 0.0)),
                    method,
                    model,
                    log_id,
                    now,
                ),
            )
        await db.commit()
    return await list_signals(prospect_id=prospect_id, product_id=product_id, db_path=db_path)


async def list_signals(
    prospect_id: str | None = None,
    product_id: str | None = None,
    db_path: Path | None = None,
) -> list[dict]:
    clauses, params = [], []
    if prospect_id:
        clauses.append("s.prospect_id = ?")
        params.append(prospect_id)
    if product_id:
        clauses.append("s.product_id = ?")
        params.append(product_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT s.*, p.company_name, pr.name AS product_name
        FROM signal s
        LEFT JOIN prospect p ON p.id = s.prospect_id
        LEFT JOIN product pr ON pr.id = s.product_id
        {where}
        ORDER BY s.created_at DESC, s.confidence DESC
    """
    async with get_db(db_path) as db:
        async with db.execute(sql, tuple(params)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def save_score(
    prospect_id: str,
    product_id: str,
    fit_score: float,
    intent_score: float,
    formula_score: float,
    llm_adjustment: float,
    total_score: float,
    tier: str,
    rationale: str,
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    sid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO score (
                id, prospect_id, product_id, fit_score, intent_score, formula_score,
                llm_adjustment, total_score, tier, rationale, method, model, log_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(prospect_id, product_id) DO UPDATE SET
                fit_score = excluded.fit_score,
                intent_score = excluded.intent_score,
                formula_score = excluded.formula_score,
                llm_adjustment = excluded.llm_adjustment,
                total_score = excluded.total_score,
                tier = excluded.tier,
                rationale = excluded.rationale,
                method = excluded.method,
                model = excluded.model,
                log_id = excluded.log_id,
                created_at = excluded.created_at
            """,
            (
                sid,
                prospect_id,
                product_id,
                fit_score,
                intent_score,
                formula_score,
                llm_adjustment,
                total_score,
                tier,
                rationale,
                method,
                model,
                log_id,
                now,
            ),
        )
        await db.commit()
    rows = await list_pipeline_scores(product_id=product_id, best_per_prospect=False, db_path=db_path)
    for r in rows:
        if r["prospect_id"] == prospect_id and r["product_id"] == product_id:
            return r
    return {}


async def list_pipeline_scores(
    product_id: str | None = None,
    best_per_prospect: bool = True,
    db_path: Path | None = None,
) -> list[dict]:
    where = "WHERE s.product_id = ?" if product_id else ""
    params = (product_id,) if product_id else ()
    sql = f"""
        SELECT s.*, p.company_name, p.domain, p.industry, p.size, p.location,
               p.contact_name, p.role, p.email, pr.name AS product_name
        FROM score s
        JOIN prospect p ON p.id = s.prospect_id
        JOIN product pr ON pr.id = s.product_id
        {where}
        ORDER BY s.total_score DESC, p.company_name ASC
    """
    async with get_db(db_path) as db:
        async with db.execute(sql, params) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    if product_id or not best_per_prospect:
        return rows
    best: dict[str, dict] = {}
    for r in rows:
        pid = r["prospect_id"]
        if pid not in best or r["total_score"] > best[pid]["total_score"]:
            best[pid] = r
    return list(best.values())


async def save_email_draft(
    prospect_id: str,
    product_id: str,
    problem_statement: str,
    subject: str = "",
    body: str = "",
    personalisation_points: list[str] | None = None,
    status: str = "draft",
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    eid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO email_draft (
                id, prospect_id, product_id, problem_statement, subject, body,
                personalisation_points_json, status, method, model, log_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(prospect_id, product_id) DO UPDATE SET
                problem_statement = CASE WHEN excluded.problem_statement != '' THEN excluded.problem_statement ELSE email_draft.problem_statement END,
                subject = CASE WHEN excluded.subject != '' THEN excluded.subject ELSE email_draft.subject END,
                body = CASE WHEN excluded.body != '' THEN excluded.body ELSE email_draft.body END,
                personalisation_points_json = CASE WHEN excluded.personalisation_points_json != '[]' THEN excluded.personalisation_points_json ELSE email_draft.personalisation_points_json END,
                status = CASE
                    WHEN email_draft.status IN ('draft', 'approved', 'rejected')
                         AND excluded.status IN ('problem_ready', 'rule_problem_only')
                    THEN email_draft.status
                    ELSE excluded.status
                END,
                method = excluded.method,
                model = excluded.model,
                log_id = excluded.log_id,
                updated_at = excluded.updated_at
            """,
            (
                eid,
                prospect_id,
                product_id,
                problem_statement,
                subject,
                body,
                json.dumps(personalisation_points or []),
                status,
                method,
                model,
                log_id,
                now,
                now,
            ),
        )
        await db.commit()
    drafts = await list_email_drafts(product_id=product_id, db_path=db_path)
    for d in drafts:
        if d["prospect_id"] == prospect_id and d["product_id"] == product_id:
            return d
    return {}


async def update_email_draft(
    draft_id: str,
    subject: str | None = None,
    body: str | None = None,
    status: str | None = None,
    db_path: Path | None = None,
) -> dict | None:
    fields, params = [], []
    if subject is not None:
        fields.append("subject = ?")
        params.append(subject)
    if body is not None:
        fields.append("body = ?")
        params.append(body)
    if status is not None:
        fields.append("status = ?")
        params.append(status)
    if not fields:
        return await get_email_draft(draft_id, db_path=db_path)
    fields.append("updated_at = ?")
    params.append(utcnow_iso())
    params.append(draft_id)
    async with get_db(db_path) as db:
        await db.execute(f"UPDATE email_draft SET {', '.join(fields)} WHERE id = ?", tuple(params))
        await db.commit()
    return await get_email_draft(draft_id, db_path=db_path)


async def get_email_draft(draft_id: str, db_path: Path | None = None) -> dict | None:
    sql = """
        SELECT e.*, p.company_name, p.contact_name, p.role, p.email AS contact_email,
               pr.name AS product_name, sc.total_score, sc.tier
        FROM email_draft e
        JOIN prospect p ON p.id = e.prospect_id
        JOIN product pr ON pr.id = e.product_id
        LEFT JOIN score sc ON sc.prospect_id = e.prospect_id AND sc.product_id = e.product_id
        WHERE e.id = ?
    """
    async with get_db(db_path) as db:
        async with db.execute(sql, (draft_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["personalisation_points"] = _jload(d.pop("personalisation_points_json", "[]"), [])
            return d


async def list_email_drafts(product_id: str | None = None, db_path: Path | None = None) -> list[dict]:
    where = "WHERE e.product_id = ?" if product_id else ""
    params = (product_id,) if product_id else ()
    sql = f"""
        SELECT e.*, p.company_name, p.contact_name, p.role, p.email AS contact_email,
               pr.name AS product_name, sc.total_score, sc.tier
        FROM email_draft e
        JOIN prospect p ON p.id = e.prospect_id
        JOIN product pr ON pr.id = e.product_id
        LEFT JOIN score sc ON sc.prospect_id = e.prospect_id AND sc.product_id = e.product_id
        {where}
        ORDER BY COALESCE(sc.total_score, 0) DESC, e.updated_at DESC
    """
    async with get_db(db_path) as db:
        async with db.execute(sql, params) as cur:
            out = []
            for row in await cur.fetchall():
                d = dict(row)
                d["personalisation_points"] = _jload(d.pop("personalisation_points_json", "[]"), [])
                out.append(d)
            return out


# ── Replies ─────────────────────────────────────────────────────────────────

async def save_reply(
    text: str,
    label: str,
    sentiment: str,
    next_action: str,
    confidence: float,
    rationale: str = "",
    prospect_id: str = "",
    prospect_name: str = "",
    company_name: str = "",
    sender_email: str = "",
    method: str = "llm",
    model: str = "",
    log_id: str = "",
    reply_id: str | None = None,
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    rid = reply_id or new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO reply (
                id, prospect_id, prospect_name, company_name, sender_email, text,
                label, sentiment, next_action, confidence, rationale,
                method, model, log_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                label = excluded.label,
                sentiment = excluded.sentiment,
                next_action = excluded.next_action,
                confidence = excluded.confidence,
                rationale = excluded.rationale,
                method = excluded.method,
                model = excluded.model,
                log_id = excluded.log_id
            """,
            (
                rid,
                prospect_id,
                prospect_name,
                company_name,
                sender_email,
                text,
                label,
                sentiment,
                next_action,
                confidence,
                rationale,
                method,
                model,
                log_id,
                now,
            ),
        )
        await db.commit()
        async with db.execute("SELECT * FROM reply WHERE id = ?", (rid,)) as cur:
            return dict(await cur.fetchone())


async def list_replies(db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM reply ORDER BY created_at DESC") as cur:
            return [dict(r) for r in await cur.fetchall()]


# ── Task Queue ──────────────────────────────────────────────────────────────

async def enqueue_task(
    task_type: str,
    payload: dict,
    max_attempts: int = 3,
    db_path: Path | None = None,
) -> dict:
    now = utcnow_iso()
    tid = new_id()
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO task_queue (
                id, task_type, payload_json, status, attempts, max_attempts,
                error, result_json, created_at, updated_at
            ) VALUES (?, ?, ?, 'queued', 0, ?, '', '', ?, ?)
            """,
            (tid, task_type, json.dumps(payload), max_attempts, now, now),
        )
        await db.commit()
        async with db.execute("SELECT * FROM task_queue WHERE id = ?", (tid,)) as cur:
            d = dict(await cur.fetchone())
            d["payload"] = _jload(d.pop("payload_json", "{}"), {})
            return d


async def claim_next_task(db_path: Path | None = None) -> dict | None:
    now = utcnow_iso()
    async with get_db(db_path) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT * FROM task_queue WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1"
        ) as cur:
            row = await cur.fetchone()
            if not row:
                await db.commit()
                return None
            tid = row["id"]
            await db.execute(
                "UPDATE task_queue SET status = 'running', attempts = attempts + 1, updated_at = ? WHERE id = ?",
                (now, tid),
            )
            await db.commit()
        async with db.execute("SELECT * FROM task_queue WHERE id = ?", (tid,)) as cur:
            d = dict(await cur.fetchone())
            d["payload"] = _jload(d.pop("payload_json", "{}"), {})
            return d


async def complete_task(task_id: str, result: dict | None = None, db_path: Path | None = None) -> None:
    async with get_db(db_path) as db:
        await db.execute(
            "UPDATE task_queue SET status = 'done', error = '', result_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(result or {}), utcnow_iso(), task_id),
        )
        await db.commit()


async def requeue_or_fail_task(task_id: str, error: str, db_path: Path | None = None) -> str:
    async with get_db(db_path) as db:
        async with db.execute("SELECT attempts, max_attempts FROM task_queue WHERE id = ?", (task_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return "failed"
        new_status = "queued" if row["attempts"] < row["max_attempts"] else "failed"
        await db.execute(
            "UPDATE task_queue SET status = ?, error = ?, updated_at = ? WHERE id = ?",
            (new_status, error[:500], utcnow_iso(), task_id),
        )
        await db.commit()
        return new_status


async def list_tasks(limit: int = 100, db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM task_queue ORDER BY created_at DESC LIMIT ?", (limit,)) as cur:
            out = []
            for r in await cur.fetchall():
                d = dict(r)
                d["payload"] = _jload(d.pop("payload_json", "{}"), {})
                d["result"] = _jload(d.pop("result_json", ""), {})
                out.append(d)
            return out


async def reset_interrupted_tasks(db_path: Path | None = None) -> int:
    """Re-queue any tasks left in 'running' state after an abrupt shutdown."""
    async with get_db(db_path) as db:
        cur = await db.execute(
            "UPDATE task_queue SET status = 'queued', error = COALESCE(NULLIF(error, ''), 'Interrupted before completion; re-queued'), updated_at = ? WHERE status = 'running'",
            (utcnow_iso(),),
        )
        await db.commit()
        return cur.rowcount


async def count_queued_tasks(db_path: Path | None = None) -> int:
    async with get_db(db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM task_queue WHERE status IN ('queued', 'running')") as cur:
            row = await cur.fetchone()
            return int(row[0]) if row else 0


# ── Inference Logs & Settings ───────────────────────────────────────────────

async def insert_inference_log(
    log_id: str,
    ts: str,
    task: str,
    model: str,
    host: str,
    transport: str,
    prompt_tokens: int,
    output_tokens: int,
    latency_ms: int,
    ok: bool,
    error: str = "",
    db_path: Path | None = None,
) -> None:
    async with get_db(db_path) as db:
        await db.execute(
            """
            INSERT INTO inference_log (
                id, ts, task, model, host, transport, prompt_tokens,
                output_tokens, latency_ms, ok, error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log_id,
                ts,
                task,
                model,
                host,
                transport,
                prompt_tokens,
                output_tokens,
                latency_ms,
                1 if ok else 0,
                error[:500],
            ),
        )
        await db.commit()


async def list_inference_logs(limit: int = 100, db_path: Path | None = None) -> list[dict]:
    async with get_db(db_path) as db:
        async with db.execute("SELECT * FROM inference_log ORDER BY ts DESC LIMIT ?", (limit,)) as cur:
            rows = await cur.fetchall()
            return [{**dict(r), "ok": bool(r["ok"])} for r in rows]


async def get_inference_stats(db_path: Path | None = None) -> dict:
    async with get_db(db_path) as db:
        async with db.execute(
            """
            SELECT
                COUNT(*) AS total_calls,
                SUM(CASE WHEN ok = 1 THEN 1 ELSE 0 END) AS ok_calls,
                SUM(CASE WHEN ok = 0 THEN 1 ELSE 0 END) AS failed_calls,
                COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                COALESCE(SUM(output_tokens), 0) AS output_tokens,
                COALESCE(AVG(CASE WHEN ok = 1 THEN latency_ms END), 0) AS avg_latency_ms
            FROM inference_log
            """
        ) as cur:
            row = dict(await cur.fetchone())
            return {k: (round(v, 1) if k == "avg_latency_ms" and v is not None else (v or 0)) for k, v in row.items()}


async def get_setting(key: str, default: str = "", db_path: Path | None = None) -> str:
    async with get_db(db_path) as db:
        async with db.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return row["value"] if row else default


async def set_setting(key: str, value: str, db_path: Path | None = None) -> None:
    async with get_db(db_path) as db:
        await db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await db.commit()
