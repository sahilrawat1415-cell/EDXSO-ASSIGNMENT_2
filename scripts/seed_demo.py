"""Standalone offline seed loader script."""

import asyncio
import json

from harvey.db.session import init_db_sync
from harvey.research.importer import load_seed_dataset

if __name__ == "__main__":
    init_db_sync()
    summary = asyncio.run(load_seed_dataset())
    print(json.dumps(summary, indent=2))
