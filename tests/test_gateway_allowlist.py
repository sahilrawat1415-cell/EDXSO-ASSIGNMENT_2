"""Tests proving strict localhost-only inference and zero paid/cloud LLM dependencies."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

from harvey.db.repository import list_inference_logs
from harvey.db.session import init_db_sync
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import ExternalHostForbidden, validate_local_host
from harvey.local_ai.schemas import ProblemStatementOutput
from harvey.paths import PROJECT_ROOT


def test_localhost_allowlist_accepts_local_hosts():
    assert validate_local_host("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert validate_local_host("http://localhost:11434") == "http://localhost:11434"


@pytest.mark.parametrize(
    "bad_host",
    [
        "https://api.openai.com/v1",
        "https://api.anthropic.com",
        "https://generativelanguage.googleapis.com",
        "https://api.groq.com/openai/v1",
        "http://192.168.1.50:11434",
        "ftp://localhost:11434",
    ],
)
def test_localhost_allowlist_rejects_external_hosts(bad_host: str):
    with pytest.raises(ExternalHostForbidden):
        validate_local_host(bad_host)


def test_gateway_blocks_external_host_and_logs_refusal(tmp_path: Path):
    db_path = tmp_path / "test.db"
    jsonl_path = tmp_path / "inference.jsonl"
    init_db_sync(db_path)

    gw = LocalAIGateway(db_path=db_path, jsonl_path=jsonl_path)
    with pytest.raises(ExternalHostForbidden):
        asyncio.run(
            gw.run_structured(
                task="test_external",
                system_prompt="test",
                user_prompt="test",
                schema_model=ProblemStatementOutput,
                host_override="https://api.openai.com/v1",
            )
        )

    logs = asyncio.run(list_inference_logs(db_path=db_path))
    assert len(logs) == 1
    assert logs[0]["ok"] is False
    assert logs[0]["transport"] == "blocked-external"
    assert "api.openai.com" in logs[0]["error"]


def test_no_paid_cloud_sdks_in_dependencies_or_python_source():
    banned = ("openai", "anthropic", "google-generativeai", "google.generativeai", "cohere", "groq")
    for fname in ("requirements.txt", "pyproject.toml"):
        content = (PROJECT_ROOT / fname).read_text(encoding="utf-8").lower()
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for pkg in banned:
                assert not re.search(rf"\b{re.escape(pkg)}\b", stripped), f"Found banned dependency {pkg} in {fname}"

    for py_file in (PROJECT_ROOT / "harvey").rglob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        for line in src.splitlines():
            s = line.strip()
            if s.startswith(("import ", "from ")):
                for pkg in ("openai", "anthropic", "google.generativeai", "groq", "codex"):
                    assert pkg not in s.lower(), f"Banned import {pkg} in {py_file}"
