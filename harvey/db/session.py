"""Async SQLite connection manager with WAL mode and busy timeout."""

from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3

import aiosqlite

from harvey.paths import DB_PATH

BUSY_TIMEOUT_MS = 30_000


def ensure_db_dir(db_path: Path | None = None) -> Path:
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@asynccontextmanager
async def get_db(db_path: Path | None = None):
    """Yield an aiosqlite connection configured with WAL mode and row factory."""
    path = ensure_db_dir(db_path)
    async with aiosqlite.connect(str(path), timeout=BUSY_TIMEOUT_MS / 1000.0) as db:
        db.row_factory = aiosqlite.Row
        await db.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        await db.execute("PRAGMA foreign_keys = ON")
        yield db


def init_db_sync(db_path: Path | None = None) -> Path:
    """Initialize SQLite schema synchronously (safe for CLI/startup/tests)."""
    from harvey.db.schema import MIGRATIONS

    path = ensure_db_dir(db_path)
    with sqlite3.connect(str(path), timeout=BUSY_TIMEOUT_MS / 1000.0) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        conn.execute("PRAGMA foreign_keys = ON")
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        for idx, sql in enumerate(MIGRATIONS, start=1):
            if idx > current:
                conn.executescript(sql)
                conn.execute(f"PRAGMA user_version = {idx}")
        conn.commit()
    return path
