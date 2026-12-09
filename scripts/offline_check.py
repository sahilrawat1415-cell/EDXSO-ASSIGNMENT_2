"""Offline Acceptance Check — proves 0 non-localhost outbound sockets across all 8 AI workflows."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import tempfile
from pathlib import Path

# Force HuggingFace / SentenceTransformers strictly offline
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HARVEY_OFFLINE_EMBEDDINGS"] = "1"

from harvey.agents.runner import run_full_pipeline
from harvey.db.repository import list_inference_logs
from harvey.db.session import init_db_sync
from harvey.local_ai.gateway import LocalAIGateway
from harvey.research.importer import load_seed_dataset

LOCAL_IPS = {"127.0.0.1", "localhost", "::1"}
_ORIG_CREATE_CONNECTION = socket.create_connection


def main() -> int:
    observed_hosts: list[tuple[str, int]] = []
    non_local_hosts: list[tuple[str, int]] = []

    def guarded_create_connection(address, *args, **kwargs):
        host, port = address[0], address[1]
        observed_hosts.append((str(host), int(port)))
        if str(host).lower() not in LOCAL_IPS:
            non_local_hosts.append((str(host), int(port)))
            raise RuntimeError(f"OFFLINE VIOLATION: Attempted outbound socket to {host}:{port}")
        return _ORIG_CREATE_CONNECTION(address, *args, **kwargs)

    socket.create_connection = guarded_create_connection
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "offline_test.db"
            jsonl_path = tmp_dir / "offline_inference.jsonl"
            init_db_sync(db_path)
            asyncio.run(load_seed_dataset(db_path=db_path))

            gw = LocalAIGateway(db_path=db_path, jsonl_path=jsonl_path)
            print("Running all 8 local AI workflows against local Ollama (non-localhost sockets blocked)...", flush=True)
            summary = asyncio.run(
                run_full_pipeline(
                    gw,
                    prospect_limit=2,
                    email_limit=2,
                    reply_limit=3,
                    db_path=db_path,
                )
            )
            logs = asyncio.run(list_inference_logs(limit=100, db_path=db_path))

        evidence_dir = Path(__file__).resolve().parent.parent / "docs" / "evidence"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / "offline_inference_sample.jsonl").write_text(
            "\n".join(json.dumps(l) for l in logs) + "\n", encoding="utf-8"
        )
        (evidence_dir / "offline_summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )

        print("=== OFFLINE ACCEPTANCE TEST SUMMARY ===")
        print(json.dumps(summary, indent=2))
        print(f"Total local model calls logged: {len(logs)}")
        print(f"Unique hosts dialed by socket.create_connection: {sorted(set(observed_hosts))}")
        print(f"Non-localhost outbound connections: {len(non_local_hosts)}")
        assert len(non_local_hosts) == 0, f"Detected non-localhost calls: {non_local_hosts}"
        assert len(logs) >= 10, "Expected multiple logged local LLM inference calls"
        assert all(log["host"].startswith(("http://127.0.0.1", "http://localhost")) for log in logs)
        print("PASS: All 8 local AI workflows completed with 0 non-localhost connections.")
        return 0
    finally:
        socket.create_connection = _ORIG_CREATE_CONNECTION


if __name__ == "__main__":
    raise SystemExit(main())
