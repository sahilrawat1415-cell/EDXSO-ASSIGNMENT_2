"""Background worker that drains queued AI tasks whenever local Ollama returns."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from weakref import WeakKeyDictionary

from harvey.agents.runner import execute_queued_task
from harvey.db.repository import (
    claim_next_task,
    complete_task,
    requeue_or_fail_task,
    reset_interrupted_tasks,
)
from harvey.local_ai.gateway import LocalAIGateway
from harvey.local_ai.ollama_client import LocalModelUnavailable, check_health

logger = logging.getLogger("harvey.queue")

_LOOP_LOCKS: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()


def _get_drain_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _LOOP_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _LOOP_LOCKS[loop] = lock
    return lock


async def drain_queue_once(
    gateway: LocalAIGateway | None = None,
    db_path: Path | None = None,
    max_tasks: int = 25,
) -> dict:
    """Process currently queued tasks while local Ollama is healthy."""
    async with _get_drain_lock():
        gw = gateway or LocalAIGateway(db_path=db_path)
        model = await gw.resolve_model()
        health = await check_health(model=model)
        if not health.available or not health.model_installed:
            return {"processed": 0, "requeued": 0, "failed": 0, "skipped_reason": health.error}

        processed = 0
        requeued = 0
        failed = 0
        for _ in range(max_tasks):
            task = await claim_next_task(db_path=db_path)
            if not task:
                break
            try:
                res = await execute_queued_task(gw, task["task_type"], task["payload"], db_path=db_path)
                await complete_task(task["id"], res, db_path=db_path)
                processed += 1
            except asyncio.CancelledError:
                await requeue_or_fail_task(task["id"], "Task cancelled during worker shutdown", db_path=db_path)
                raise
            except LocalModelUnavailable as exc:
                status = await requeue_or_fail_task(task["id"], str(exc), db_path=db_path)
                if status == "queued":
                    requeued += 1
                else:
                    failed += 1
                break
            except Exception as exc:
                status = await requeue_or_fail_task(task["id"], str(exc), db_path=db_path)
                if status == "queued":
                    requeued += 1
                else:
                    failed += 1
        return {"processed": processed, "requeued": requeued, "failed": failed}


class QueueWorker:
    """Periodic background loop (30s interval) to drain queued tasks when Ollama recovers."""

    def __init__(self, db_path: Path | None = None, interval_seconds: float = 30.0):
        self.db_path = db_path
        self.interval_seconds = interval_seconds
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._loop(), name="harvey-queue-worker")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        try:
            recovered = await reset_interrupted_tasks(db_path=self.db_path)
            if recovered:
                logger.info("Recovered %s interrupted queue task(s).", recovered)
        except Exception as exc:
            logger.warning("Failed resetting interrupted tasks: %s", exc)
        while not self._stop.is_set():
            try:
                await drain_queue_once(db_path=self.db_path)
            except Exception as exc:
                logger.warning("Queue worker cycle error: %s", exc)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.interval_seconds)
            except asyncio.TimeoutError:
                continue
