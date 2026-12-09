"""Canonical filesystem locations for the Harvey Local checkout."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("HARVEY_DATA_DIR", str(PROJECT_ROOT / "data")))
DB_PATH = Path(os.environ.get("HARVEY_DB_PATH", str(DATA_DIR / "harvey_local.db")))
LOGS_DIR = DATA_DIR / "logs"
INFERENCE_LOG_PATH = LOGS_DIR / "inference.jsonl"
SEED_DIR = PROJECT_ROOT / "data" / "seed"
CONFIG_DIR = PROJECT_ROOT / "config"
PROMPTS_DIR = Path(__file__).resolve().parent / "local_ai" / "prompts"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
LEGACY_WEB_DIR = Path(__file__).resolve().parent / "web"
