"""Local Sentence Transformers embeddings with strict offline cache support."""

from __future__ import annotations

import logging
import math
import os
import re
from collections import Counter

import numpy as np

logger = logging.getLogger("harvey.local_ai.embeddings")

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_MODEL_INSTANCE = None
_MODEL_MODE = "unloaded"  # sentence-transformer | unavailable


def _offline_only() -> bool:
    return os.environ.get("HARVEY_OFFLINE_EMBEDDINGS", "0") == "1" or os.environ.get("HF_HUB_OFFLINE", "0") == "1"


def get_embedding_model(allow_download: bool = True):
    """Load SentenceTransformer from local disk first; download only if online & permitted."""
    global _MODEL_INSTANCE, _MODEL_MODE
    if _MODEL_INSTANCE is not None:
        return _MODEL_INSTANCE

    model_name = os.environ.get("HARVEY_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
    try:
        from sentence_transformers import SentenceTransformer

        try:
            _MODEL_INSTANCE = SentenceTransformer(model_name, local_files_only=True)
            _MODEL_MODE = "sentence-transformer"
            return _MODEL_INSTANCE
        except Exception:
            if not allow_download or _offline_only():
                _MODEL_MODE = "unavailable"
                return None
            _MODEL_INSTANCE = SentenceTransformer(model_name, local_files_only=False)
            _MODEL_MODE = "sentence-transformer"
            return _MODEL_INSTANCE
    except Exception as exc:
        logger.warning("SentenceTransformer unavailable: %s", exc)
        _MODEL_MODE = "unavailable"
        return None


def embedding_status() -> dict:
    model = get_embedding_model(allow_download=False)
    return {
        "model": os.environ.get("HARVEY_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        "ready": model is not None,
        "mode": _MODEL_MODE,
        "offline_forced": _offline_only(),
    }


def embed_text(text: str, allow_download: bool = False) -> tuple[np.ndarray | None, str]:
    """Return normalized float32 embedding vector and method tag."""
    clean = (text or "").strip()
    if not clean:
        return None, "empty"
    model = get_embedding_model(allow_download=allow_download)
    if model is not None:
        vec = model.encode(clean, normalize_embeddings=True)
        return np.asarray(vec, dtype=np.float32), "sentence-transformer"
    return None, "unavailable"


def to_blob(vec: np.ndarray | None) -> bytes | None:
    if vec is None:
        return None
    return np.asarray(vec, dtype=np.float32).tobytes()


def from_blob(blob: bytes | None) -> np.ndarray | None:
    if not blob:
        return None
    return np.frombuffer(blob, dtype=np.float32)


def _token_cosine(text_a: str, text_b: str) -> float:
    toks_a = Counter(re.findall(r"[a-z0-9]{2,}", (text_a or "").lower()))
    toks_b = Counter(re.findall(r"[a-z0-9]{2,}", (text_b or "").lower()))
    if not toks_a or not toks_b:
        return 0.0
    common = set(toks_a) & set(toks_b)
    dot = sum(toks_a[w] * toks_b[w] for w in common)
    na = math.sqrt(sum(v * v for v in toks_a.values()))
    nb = math.sqrt(sum(v * v for v in toks_b.values()))
    return float(dot / (na * nb)) if na and nb else 0.0


def semantic_similarity(
    blob_a: bytes | None,
    blob_b: bytes | None,
    fallback_text_a: str = "",
    fallback_text_b: str = "",
) -> tuple[float, str]:
    """Compute cosine similarity in [0, 1] using local embeddings or deterministic token fallback."""
    vec_a = from_blob(blob_a)
    vec_b = from_blob(blob_b)
    if vec_a is not None and vec_b is not None and vec_a.shape == vec_b.shape:
        denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
        if denom > 0:
            cos = float(np.dot(vec_a, vec_b) / denom)
            return max(0.0, min(1.0, cos)), "sentence-transformer"
    return _token_cosine(fallback_text_a, fallback_text_b), "token-cosine-fallback"
