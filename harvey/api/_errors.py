"""Shared FastAPI error helper for Ollama-down queueing."""

from __future__ import annotations

from fastapi import HTTPException

from harvey.db.repository import enqueue_task


async def raise_ollama_503_batch(task_type: str, payloads: list[dict], err: Exception, db_path=None):
    queued_ids = []
    for payload in payloads:
        queued = await enqueue_task(task_type, payload, db_path=db_path)
        queued_ids.append(queued["id"])
    raise HTTPException(
        status_code=503,
        detail={
            "error": "local_model_unavailable",
            "message": str(err),
            "queued_task_id": queued_ids[0],
            "queued_task_ids": queued_ids,
            "queued_count": len(queued_ids),
            "task_type": task_type,
            "hint": "Start Ollama (`ollama serve`) and ensure your selected Qwen3 model is pulled (`ollama pull qwen3:4b`). Queued tasks will drain automatically.",
        },
    )


async def raise_ollama_503(task_type: str, payload: dict, err: Exception, db_path=None):
    await raise_ollama_503_batch(task_type, [payload], err, db_path=db_path)
