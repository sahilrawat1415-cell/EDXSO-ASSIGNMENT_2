"""Harvey Local — Zero-cost multi-product AI sales agent powered by Ollama."""

import sys
from pathlib import Path

from dotenv import load_dotenv

if sys.version_info < (3, 11):  # pragma: no cover
    raise RuntimeError(
        f"Harvey Local requires Python 3.11+, got {sys.version_info.major}.{sys.version_info.minor}."
    )

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

__version__ = "0.3.1-local"
