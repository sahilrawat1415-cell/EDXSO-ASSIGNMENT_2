"""Harvey Local CLI — setup, serve dashboard, hardware check, pipeline run, and offline proof."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

import uvicorn

from harvey.db.session import init_db_sync
from harvey.local_ai.embeddings import get_embedding_model
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.hardware import detect_hardware
from harvey.local_ai.ollama_client import LocalModelUnavailable, check_health, cli_list_models, cli_pull_model
from harvey.research.importer import load_seed_dataset


def cmd_hardware(_args):
    hw = detect_hardware().to_dict()
    print(json.dumps(hw, indent=2))


def cmd_status(_args):
    init_db_sync()
    hw = detect_hardware()
    health = asyncio.run(check_health(model=hw.recommended_model))
    print(json.dumps({"hardware": hw.to_dict(), "ollama": health.to_dict(), "cli_models": cli_list_models() if health.available else []}, indent=2))


def cmd_pull(args):
    model = args.model or detect_hardware().recommended_model
    print(f"Pulling {model} via Ollama CLI...")
    ok, output = cli_pull_model(model)
    print(output)
    sys.exit(0 if ok else 1)


def cmd_seed(_args):
    init_db_sync()
    summary = asyncio.run(load_seed_dataset())
    print("Seed loaded:", json.dumps(summary, indent=2))


def cmd_cache_embeddings(_args):
    print("Caching local Sentence Transformer model (all-MiniLM-L6-v2)...")
    model = get_embedding_model(allow_download=True)
    if model is None:
        print("Failed to load Sentence Transformer model.", file=sys.stderr)
        sys.exit(1)
    print("Embedding model ready on local disk.")


def cmd_run_pipeline(args):
    init_db_sync()
    asyncio.run(load_seed_dataset())
    gw = LocalAIGateway()
    from harvey.agents.runner import run_full_pipeline

    try:
        res = asyncio.run(
            run_full_pipeline(
                gw,
                prospect_limit=args.limit,
                email_limit=args.emails,
                reply_limit=args.replies,
            )
        )
    except LocalModelUnavailable as exc:
        print(f"Local Ollama unavailable: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(res, indent=2))


def cmd_serve(args):
    init_db_sync()
    uvicorn.run("harvey.dashboard:app", host=args.host, port=args.port, reload=args.reload)


def main():
    parser = argparse.ArgumentParser(prog="harvey", description="Harvey Local — Zero-Cost Multi-Product AI Sales Agent")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("hardware", help="Detect CPU/RAM/GPU and print recommended model tier")
    sub.add_parser("status", help="Check local Ollama availability and installed models")

    p_pull = sub.add_parser("pull-model", help="Pull recommended or specified Qwen3 model via ollama CLI")
    p_pull.add_argument("--model", default="", help="Model tag, e.g. qwen3:4b")

    sub.add_parser("seed", help="Load sample company, products, prospects, and replies into SQLite")
    sub.add_parser("cache-embeddings", help="Download and cache Sentence Transformers model for offline use")

    p_run = sub.add_parser("run-pipeline", help="Run all 8 local AI sales workflows")
    p_run.add_argument("--limit", type=int, default=6, help="Prospect count limit")
    p_run.add_argument("--emails", type=int, default=3, help="Draft email count")
    p_run.add_argument("--replies", type=int, default=6, help="Sample replies to classify")

    p_serve = sub.add_parser("dashboard", help="Run the FastAPI + React dashboard locally")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=int(os.environ.get("HARVEY_DASHBOARD_PORT", "5555")))
    p_serve.add_argument("--reload", action="store_true")

    args = parser.parse_args()
    handlers = {
        "hardware": cmd_hardware,
        "status": cmd_status,
        "pull-model": cmd_pull,
        "seed": cmd_seed,
        "cache-embeddings": cmd_cache_embeddings,
        "run-pipeline": cmd_run_pipeline,
        "dashboard": cmd_serve,
    }
    if args.command in handlers:
        handlers[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
