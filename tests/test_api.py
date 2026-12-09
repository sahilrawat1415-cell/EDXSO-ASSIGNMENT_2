"""FastAPI endpoint tests including HTTP 503 + task queueing when Ollama is offline."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from harvey import paths
from harvey.dashboard import create_app
from harvey.db import session as session_mod
from harvey.local_ai import gateway as gw_mod
from harvey.local_ai.ollama_client import LocalModelUnavailable


def test_api_seed_rules_and_503_queue_when_ollama_down(monkeypatch, tmp_path: Path):
    db_path = tmp_path / "api_test.db"
    jsonl_path = tmp_path / "api_inference.jsonl"

    monkeypatch.setattr(paths, "DB_PATH", db_path)
    monkeypatch.setattr(paths, "INFERENCE_LOG_PATH", jsonl_path)
    monkeypatch.setattr(session_mod, "DB_PATH", db_path)
    monkeypatch.setattr(gw_mod, "INFERENCE_LOG_PATH", jsonl_path)

    async def fake_chat_down(*args, **kwargs):
        raise LocalModelUnavailable("Ollama not running on 127.0.0.1:11434")

    monkeypatch.setattr(gw_mod, "chat_json", fake_chat_down)

    app = create_app()
    with TestClient(app) as client:
        # 1. Hardware endpoint works without Ollama
        hw = client.get("/api/system/hardware")
        assert hw.status_code == 200
        assert hw.json()["hardware"]["recommended_model"].startswith("qwen3:")

        # 2. Seed offline demo data
        seed = client.post("/api/prospects/seed")
        assert seed.status_code == 200
        assert seed.json()["products_loaded"] == 3
        assert seed.json()["prospects_loaded"] >= 20

        # 3. Deterministic rule-based scoring & reply classification work with Ollama down
        rule_score = client.post("/api/scoring/run", json={"limit": 2, "mode": "rule"})
        assert rule_score.status_code == 200
        assert rule_score.json()["scores"][0]["method"] == "rule"

        rule_rep = client.post("/api/replies/classify", json={"text": "Unsubscribe me now", "mode": "rule"})
        assert rule_rep.status_code == 200
        assert rule_rep.json()["replies"][0]["label"] == "unsubscribe"
        assert rule_rep.json()["replies"][0]["method"] == "rule"

        # 4. Calling an LLM endpoint when Ollama is down returns 503 + queues task (no cloud fallback!)
        resp_503 = client.post("/api/company/profile")
        assert resp_503.status_code == 503
        detail = resp_503.json()["detail"]
        assert detail["error"] == "local_model_unavailable"
        assert detail["queued_task_id"]

        queue_resp = client.get("/api/queue")
        assert queue_resp.status_code == 200
        assert queue_resp.json()["queued_count"] >= 1

        # 5. Built React dashboard and legacy reference UI both resolve locally with no-store caching on /
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert "Harvey Local" in root_resp.text
        assert root_resp.headers.get("cache-control") == "no-store"

        font_resp = client.get("/fonts/newsreader.woff2")
        assert font_resp.status_code == 200

        legacy_resp = client.get("/legacy")
        assert legacy_resp.status_code == 200
        assert "Command Deck" in legacy_resp.text

        # 6. Batch endpoints enqueue ALL remaining items when Ollama is unavailable
        batch_503 = client.post("/api/research/run", json={"limit": 2, "mode": "llm"})
        assert batch_503.status_code == 503
        assert batch_503.json()["detail"]["queued_count"] == 6

        # 7. Product discovery queues cleanly with 503 when Ollama is down, and supports scrape + extract
        disc_503 = client.post("/api/company/discover-products", json={"scrape_website": False, "replace_existing": False})
        assert disc_503.status_code == 503
        assert disc_503.json()["detail"]["queued_task_id"]

        # Verify web scrape errors cleanly with 502 when unreachable (offline / DNS blocked)
        from harvey.api import company as company_api

        async def fake_scrape_fail(url: str):
            raise RuntimeError("offline")

        monkeypatch.setattr(company_api, "fetch_seller_site", fake_scrape_fail)
        bad_scrape = client.post("/api/company/discover-products", json={"scrape_website": True, "url": "https://example.invalid"})
        assert bad_scrape.status_code == 502
