"""Single choke point for all local LLM calls and inference audit logging."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from harvey.db.repository import get_setting, insert_inference_log, new_id, utcnow_iso
from harvey.local_ai.hardware import detect_hardware
from harvey.local_ai.ollama_client import (
    ExternalHostForbidden,
    LocalModelUnavailable,
    OllamaParseError,
    chat_json,
    get_configured_host,
    validate_local_host,
)
from harvey.paths import INFERENCE_LOG_PATH, PROMPTS_DIR

T = TypeVar("T", bound=BaseModel)


class GatewayValidationError(ValueError):
    """Raised when model output still fails schema validation after retry."""


def load_prompt(name: str) -> str:
    path = PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template missing: {path}")
    return path.read_text(encoding="utf-8")


def _append_jsonl(record: dict, jsonl_path: Path | None = None) -> None:
    path = jsonl_path or INFERENCE_LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


class LocalAIGateway:
    """All AI modules call Ollama exclusively through this gateway."""

    def __init__(
        self,
        db_path: Path | None = None,
        jsonl_path: Path | None = None,
        host_url: str | None = None,
    ):
        self.db_path = db_path
        self.jsonl_path = jsonl_path or INFERENCE_LOG_PATH
        self._explicit_host = host_url

    async def resolve_model(self, model_override: str | None = None) -> str:
        if model_override:
            return model_override
        stored = await get_setting("active_model", "", db_path=self.db_path)
        if stored:
            return stored
        env_model = os.environ.get("HARVEY_MODEL", "").strip()
        if env_model:
            return env_model
        return detect_hardware().recommended_model

    async def _record_log(
        self,
        task: str,
        model: str,
        host: str,
        transport: str,
        prompt_tokens: int,
        output_tokens: int,
        latency_ms: int,
        ok: bool,
        error: str = "",
    ) -> str:
        log_id = new_id()
        ts = utcnow_iso()
        record = {
            "id": log_id,
            "ts": ts,
            "task": task,
            "model": model,
            "host": host,
            "transport": transport,
            "prompt_tokens": prompt_tokens,
            "output_tokens": output_tokens,
            "latency_ms": latency_ms,
            "ok": ok,
            "error": error,
        }
        _append_jsonl(record, self.jsonl_path)
        await insert_inference_log(
            log_id=log_id,
            ts=ts,
            task=task,
            model=model,
            host=host,
            transport=transport,
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            ok=ok,
            error=error,
            db_path=self.db_path,
        )
        return log_id

    async def run_structured(
        self,
        task: str,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[T],
        temperature: float = 0.2,
        think: bool = False,
        model_override: str | None = None,
        host_override: str | None = None,
    ) -> tuple[T, str, str]:
        """Execute a structured JSON local inference call and log it.

        Returns `(validated_model_instance, model_used, log_id)`.
        """
        raw_host = host_override or self._explicit_host or get_configured_host()
        try:
            host = validate_local_host(raw_host)
        except ExternalHostForbidden as exc:
            await self._record_log(
                task=task,
                model=model_override or "",
                host=raw_host,
                transport="blocked-external",
                prompt_tokens=0,
                output_tokens=0,
                latency_ms=0,
                ok=False,
                error=str(exc),
            )
            raise

        model = await self.resolve_model(model_override)
        json_schema = schema_model.model_json_schema()

        last_exc: Exception | None = None
        for attempt in range(2):
            prompt_text = user_prompt
            if attempt == 1:
                prompt_text = (
                    f"{user_prompt}\n\nIMPORTANT: Your previous response was not valid JSON "
                    f"matching the schema. Return ONLY valid JSON matching all required fields."
                )
            try:
                raw_dict, p_tok, o_tok, latency_ms, transport = await chat_json(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=prompt_text,
                    json_schema=json_schema,
                    temperature=temperature,
                    think=think,
                    host_url=host,
                )
                validated = schema_model.model_validate(raw_dict)
                log_id = await self._record_log(
                    task=task,
                    model=model,
                    host=host,
                    transport=transport,
                    prompt_tokens=p_tok,
                    output_tokens=o_tok,
                    latency_ms=latency_ms,
                    ok=True,
                )
                return validated, model, log_id
            except LocalModelUnavailable as exc:
                await self._record_log(
                    task=task,
                    model=model,
                    host=host,
                    transport="ollama-unavailable",
                    prompt_tokens=0,
                    output_tokens=0,
                    latency_ms=0,
                    ok=False,
                    error=str(exc),
                )
                raise
            except (OllamaParseError, ValidationError) as exc:
                last_exc = exc
                if attempt == 1:
                    await self._record_log(
                        task=task,
                        model=model,
                        host=host,
                        transport="ollama-http-localhost",
                        prompt_tokens=0,
                        output_tokens=0,
                        latency_ms=0,
                        ok=False,
                        error=f"Schema validation failed after retry: {exc}",
                    )
                    raise GatewayValidationError(f"Model output failed schema validation: {exc}") from exc

        raise GatewayValidationError(str(last_exc or "Unknown validation error"))
