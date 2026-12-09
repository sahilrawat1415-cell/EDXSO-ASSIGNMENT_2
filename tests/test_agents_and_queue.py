"""End-to-end workflow, task-queue, and Ollama-unavailable tests using local mocked Ollama."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from harvey.agents.product_discovery import discover_company_products
from harvey.agents.runner import run_full_pipeline
from harvey.db.repository import (
    count_queued_tasks,
    enqueue_task,
    list_email_drafts,
    list_inference_logs,
    list_pipeline_scores,
    list_products,
    list_replies,
    list_tasks,
    upsert_company,
)
from harvey.db.session import init_db_sync
from harvey.local_ai import gateway as gw_mod
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import LocalModelUnavailable
from harvey.queue.worker import drain_queue_once
from harvey.research.importer import load_seed_dataset


def _fake_ollama_response(schema: dict) -> dict:
    props = schema.get("properties", {})
    if "products" in props:
        return {
            "products": [
                {
                    "name": "NVIDIA DGX Systems",
                    "description": "Turnkey enterprise AI supercomputing hardware and software stack.",
                    "price_band": "Enterprise / Custom",
                    "features": ["Tensor Core GPUs", "NVLink interconnect"],
                },
                {
                    "name": "NVIDIA NIM",
                    "description": "Containerized inference microservices for deploying foundation models.",
                    "price_band": "Enterprise / Custom",
                    "features": ["OpenAI-compatible API", "TensorRT optimization"],
                },
            ]
        }
    if "value_props" in props:
        return {
            "summary": "Northstar builds local-first B2B operational software.",
            "value_props": ["Fast setup", "Privacy-first telemetry"],
            "target_industries": ["Home Services", "B2B SaaS"],
            "differentiators": ["48-hour onboarding"],
        }
    if "buying_signals" in props:
        return {
            "industries": ["Home Services", "Healthcare Clinics"],
            "company_size": "20-150 employees",
            "roles": ["Operations Director", "Managing Partner"],
            "pains": ["Missed phone inquiries", "Manual callbacks"],
            "buying_signals": ["Uses static contact form", "Runs Google Ads"],
            "disqualifiers": ["Solo personal blog"],
        }
    if "tech_hints" in props:
        return {
            "summary": "Multi-branch operator using WordPress and Google Ads with static forms.",
            "tech_hints": ["WordPress", "Google Ads"],
            "recent_events": ["Hiring 4 technicians"],
            "pain_clues": ["No self-serve online booking widget"],
        }
    if "signals" in props:
        return {
            "signals": [
                {
                    "signal_name": "Uses static contact form",
                    "status": "present",
                    "evidence": "static contact request form",
                    "confidence": 0.92,
                }
            ]
        }
    if "problem_statement" in props:
        return {"problem_statement": "Visitors hit a static form without online booking despite active ad spend."}
    if "adjustment" in props:
        return {"adjustment": 4.0, "rationale": "Strong multi-branch fit and direct static-form signal."}
    if "subject" in props:
        return {
            "subject": "Quick idea for Apex HVAC's booking flow",
            "body": "Saw Apex HVAC runs Google Ads across 3 Phoenix branches but still routes visitors to a static form. PulseDesk lets callers book slots live.",
            "personalisation_points": ["3 Phoenix branches", "Google Ads", "static form"],
        }
    if "next_action" in props:
        return {
            "label": "interested",
            "sentiment": "positive",
            "next_action": "Send Thursday calendar slots and 3-location pricing.",
            "confidence": 0.95,
            "rationale": "Explicitly asked for pricing and Thursday times.",
        }
    raise AssertionError(f"Unexpected schema keys: {list(props)}")


def test_full_8_workflows_with_local_gateway(monkeypatch, tmp_path: Path):
    async def fake_chat_json(model, system_prompt, user_prompt, json_schema, **kwargs):
        return _fake_ollama_response(json_schema), 120, 48, 35, "ollama-http-localhost"

    monkeypatch.setattr(gw_mod, "chat_json", fake_chat_json)

    db_path = tmp_path / "pipeline.db"
    jsonl_path = tmp_path / "inference.jsonl"
    init_db_sync(db_path)
    asyncio.run(load_seed_dataset(db_path=db_path))

    gw = LocalAIGateway(db_path=db_path, jsonl_path=jsonl_path)
    summary = asyncio.run(
        run_full_pipeline(
            gw,
            prospect_limit=2,
            email_limit=2,
            reply_limit=2,
            db_path=db_path,
        )
    )

    assert summary["products_processed"] == 3
    assert summary["icps_generated"] == 3
    assert summary["prospects_processed"] == 2
    assert summary["scores_computed"] == 6
    assert summary["emails_generated"] == 2
    assert summary["replies_classified"] == 2

    best = asyncio.run(list_pipeline_scores(best_per_prospect=True, db_path=db_path))
    assert len(best) == 2
    drafts = asyncio.run(list_email_drafts(db_path=db_path))
    assert len(drafts) == 2
    replies = asyncio.run(list_replies(db_path=db_path))
    assert len(replies) == 2
    logs = asyncio.run(list_inference_logs(limit=100, db_path=db_path))
    assert len(logs) >= 15
    assert all(l["host"].startswith("http://127.0.0.1") for l in logs)
    assert jsonl_path.exists()


def test_queue_drains_when_ollama_recovers(monkeypatch, tmp_path: Path):
    db_path = tmp_path / "queue.db"
    jsonl_path = tmp_path / "queue_inference.jsonl"
    init_db_sync(db_path)

    asyncio.run(
        enqueue_task(
            "reply_classification",
            {"text": "Interested! Can we book a demo Tuesday?", "prospect_name": "Alex", "company_name": "Acme"},
            db_path=db_path,
        )
    )
    assert asyncio.run(count_queued_tasks(db_path=db_path)) == 1

    # 1) While Ollama is down, drain skips cleanly without touching external APIs
    from harvey.queue import worker as worker_mod
    from harvey.local_ai.ollama_client import OllamaHealth

    async def fake_down(model="", host_url=None):
        return OllamaHealth(False, "http://127.0.0.1:11434", [], False, model, "", "Ollama down")

    monkeypatch.setattr(worker_mod, "check_health", fake_down)
    res_down = asyncio.run(drain_queue_once(gateway=LocalAIGateway(db_path=db_path, jsonl_path=jsonl_path), db_path=db_path))
    assert res_down["processed"] == 0
    assert asyncio.run(count_queued_tasks(db_path=db_path)) == 1

    # 2) Once Ollama recovers, queue drains cleanly
    async def fake_up(model="", host_url=None):
        return OllamaHealth(True, "http://127.0.0.1:11434", ["qwen3:4b"], True, model, "ollama", "")

    async def fake_chat_json(model, system_prompt, user_prompt, json_schema, **kwargs):
        return _fake_ollama_response(json_schema), 80, 30, 22, "ollama-http-localhost"

    monkeypatch.setattr(worker_mod, "check_health", fake_up)
    monkeypatch.setattr(gw_mod, "chat_json", fake_chat_json)

    res_up = asyncio.run(drain_queue_once(gateway=LocalAIGateway(db_path=db_path, jsonl_path=jsonl_path), db_path=db_path))
    assert res_up["processed"] == 1
    assert asyncio.run(count_queued_tasks(db_path=db_path)) == 0
    tasks = asyncio.run(list_tasks(db_path=db_path))
    assert tasks[0]["status"] == "done"

    # Simulate an interrupted 'running' task after abrupt worker stop
    from harvey.db.repository import claim_next_task, reset_interrupted_tasks

    asyncio.run(enqueue_task("reply_classification", {"text": "Ping me later"}, db_path=db_path))
    claimed = asyncio.run(claim_next_task(db_path=db_path))
    assert claimed["status"] == "running"
    recovered = asyncio.run(reset_interrupted_tasks(db_path=db_path))
    assert recovered == 1
    assert asyncio.run(count_queued_tasks(db_path=db_path)) == 1


def test_discover_company_products_replaces_and_deduplicates(monkeypatch, tmp_path: Path):
    db_path = tmp_path / "discover.db"
    jsonl_path = tmp_path / "discover_inference.jsonl"
    init_db_sync(db_path)

    async def fake_chat_json(model, system_prompt, user_prompt, json_schema, **kwargs):
        return _fake_ollama_response(json_schema), 90, 45, 25, "ollama-http-localhost"

    monkeypatch.setattr(gw_mod, "chat_json", fake_chat_json)

    asyncio.run(load_seed_dataset(db_path=db_path))
    company = asyncio.run(
        upsert_company(
            name="NVIDIA",
            website="https://www.nvidia.com",
            about_text="Builds NVIDIA DGX Systems and NVIDIA NIM enterprise inference microservices.",
            raw_pages=[],
            db_path=db_path,
        )
    )
    gw = LocalAIGateway(db_path=db_path, jsonl_path=jsonl_path)

    res1 = asyncio.run(discover_company_products(gw, company_id=company["id"], replace_existing=True, db_path=db_path))
    assert res1["count"] == 2
    prods1 = asyncio.run(list_products(company["id"], db_path=db_path))
    assert [p["name"] for p in prods1] == ["NVIDIA DGX Systems", "NVIDIA NIM"]

    # Running again without replace_existing updates in-place by name rather than duplicating
    res2 = asyncio.run(discover_company_products(gw, company_id=company["id"], replace_existing=False, db_path=db_path))
    assert res2["count"] == 2
    prods2 = asyncio.run(list_products(company["id"], db_path=db_path))
    assert len(prods2) == 2
    assert {p["id"] for p in prods1} == {p["id"] for p in prods2}
