"""Strict localhost-only Ollama HTTP + CLI client."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

ALLOWED_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class ExternalHostForbidden(RuntimeError):
    """Raised whenever a non-localhost inference endpoint is configured or passed."""


class LocalModelUnavailable(RuntimeError):
    """Raised when the local Ollama service or requested local model is unavailable."""


class OllamaParseError(ValueError):
    """Raised when local model output cannot be parsed into valid JSON."""


@dataclass
class OllamaHealth:
    available: bool
    host: str
    models: list[str]
    model_installed: bool
    requested_model: str
    cli_path: str
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "host": self.host,
            "models": self.models,
            "model_installed": self.model_installed,
            "requested_model": self.requested_model,
            "cli_path": self.cli_path,
            "error": self.error,
        }


def get_configured_host() -> str:
    return os.environ.get("HARVEY_OLLAMA_HOST", DEFAULT_OLLAMA_HOST).strip() or DEFAULT_OLLAMA_HOST


def validate_local_host(host_url: str) -> str:
    """Ensure the inference URL strictly targets localhost / 127.0.0.1."""
    raw = (host_url or "").strip().rstrip("/")
    parsed = urlparse(raw)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not hostname:
        raise ExternalHostForbidden(f"Invalid local Ollama URL: {host_url!r}")
    if hostname not in ALLOWED_LOCAL_HOSTS:
        raise ExternalHostForbidden(
            f"Refused non-local host {hostname!r}. Only localhost / 127.0.0.1 inference is permitted."
        )
    return raw


def find_ollama_cli() -> str:
    """Locate the `ollama` binary on PATH or standard OS install folders."""
    on_path = shutil.which("ollama")
    if on_path:
        return on_path
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
        Path("C:/Program Files/Ollama/ollama.exe"),
        Path("/usr/local/bin/ollama"),
        Path("/opt/homebrew/bin/ollama"),
        Path("/usr/bin/ollama"),
    ]
    for path in candidates:
        if path and path.is_file():
            return str(path)
    return ""


def _model_matches(requested: str, installed: list[str]) -> bool:
    req = (requested or "").strip().lower()
    if not req:
        return bool(installed)
    norm_installed = {m.lower() for m in installed}
    if req in norm_installed:
        return True
    if ":" not in req and f"{req}:latest" in norm_installed:
        return True
    return any(m.split(":")[0] == req and ":" not in req for m in norm_installed)


def _extract_json_text(raw: str) -> str:
    cleaned = _ANSI_RE.sub("", raw or "").strip()
    cleaned = _THINK_RE.sub("", cleaned).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


async def check_health(model: str = "", host_url: str | None = None) -> OllamaHealth:
    """Ping local Ollama `/api/tags` with a 2-second timeout; never touches external hosts."""
    host = validate_local_host(host_url or get_configured_host())
    cli_path = find_ollama_cli()
    try:
        async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
            resp = await client.get(f"{host}/api/tags")
            resp.raise_for_status()
            payload = resp.json()
    except (httpx.HTTPError, ValueError, OSError) as exc:
        msg = (
            f"Local model unavailable — start Ollama (`ollama serve`) and pull "
            f"`{model or 'qwen3:4b'}`. ({type(exc).__name__})"
        )
        return OllamaHealth(
            available=False,
            host=host,
            models=[],
            model_installed=False,
            requested_model=model,
            cli_path=cli_path,
            error=msg,
        )

    models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
    installed = _model_matches(model, models)
    err = ""
    if model and not installed:
        err = f"Model `{model}` not pulled locally — run `ollama pull {model}`."
    return OllamaHealth(
        available=True,
        host=host,
        models=models,
        model_installed=installed,
        requested_model=model,
        cli_path=cli_path,
        error=err,
    )


def cli_list_models() -> list[str]:
    """Run `ollama list` via CLI and return installed model names."""
    cli = find_ollama_cli()
    if not cli:
        return []
    try:
        proc = subprocess.run([cli, "list"], capture_output=True, text=True, timeout=5)
        if proc.returncode != 0:
            return []
        lines = [ln.strip() for ln in proc.stdout.splitlines()[1:] if ln.strip()]
        return [ln.split()[0] for ln in lines if ln.split()]
    except (OSError, subprocess.TimeoutExpired):
        return []


def cli_pull_model(model: str) -> tuple[bool, str]:
    """Run `ollama pull <model>` via the Ollama CLI."""
    cli = find_ollama_cli()
    if not cli:
        return False, "Ollama CLI binary not found on system."
    try:
        proc = subprocess.run([cli, "pull", model], capture_output=True, text=True, timeout=600)
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        return proc.returncode == 0, out.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)


async def chat_json(
    model: str,
    system_prompt: str,
    user_prompt: str,
    json_schema: dict[str, Any],
    temperature: float = 0.2,
    think: bool = False,
    host_url: str | None = None,
    timeout: float | None = None,
    transport: str | None = None,
) -> tuple[dict[str, Any], int, int, int, str]:
    """Invoke local Ollama and return (parsed_json, prompt_tokens, output_tokens, latency_ms, transport_used)."""
    host = validate_local_host(host_url or get_configured_host())
    health = await check_health(model=model, host_url=host)
    if not health.available or (model and not health.model_installed):
        raise LocalModelUnavailable(health.error or "Local Ollama model unavailable.")

    selected_transport = transport or os.environ.get("HARVEY_OLLAMA_TRANSPORT", "ollama-http-localhost")
    read_timeout = timeout or float(os.environ.get("HARVEY_OLLAMA_TIMEOUT", "240"))
    started = time.perf_counter()

    if selected_transport == "ollama-cli":
        cli = find_ollama_cli()
        if not cli:
            raise LocalModelUnavailable("Ollama CLI not found for ollama-cli transport.")
        prompt_blob = (
            f"{system_prompt}\n\nReturn ONLY raw JSON matching this schema:\n"
            f"{json.dumps(json_schema)}\n\n{user_prompt}"
        )
        env = os.environ.copy()
        env["OLLAMA_HOST"] = host
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                [cli, "run", model, "--nowordwrap"],
                input=prompt_blob,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=read_timeout,
                env=env,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            raise LocalModelUnavailable(f"Ollama CLI invocation failed ({type(exc).__name__}).") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        if proc.returncode != 0:
            raise LocalModelUnavailable(proc.stderr.strip() or "ollama run failed")
        cleaned = _extract_json_text(proc.stdout)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise OllamaParseError(f"Invalid JSON from ollama CLI: {exc}") from exc
        prompt_toks = max(1, len(prompt_blob) // 4)
        out_toks = max(1, len(cleaned) // 4)
        return parsed, prompt_toks, out_toks, latency_ms, "ollama-cli"

    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "format": json_schema,
        "options": {"temperature": temperature, "repeat_penalty": 1.12, "num_predict": 1000},
        "think": think,
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=read_timeout, write=15.0, pool=5.0), trust_env=False) as client:
            resp = await client.post(f"{host}/api/chat", json=body)
            if resp.status_code == 400 and "think" in resp.text.lower():
                body.pop("think", None)
                resp = await client.post(f"{host}/api/chat", json=body)
            resp.raise_for_status()
            data = resp.json()
    except (httpx.RequestError, ValueError) as exc:
        raise LocalModelUnavailable(
            f"Local model request failed ({type(exc).__name__}); ensure `ollama serve` is running."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise LocalModelUnavailable(f"Local Ollama error {exc.response.status_code}: {exc.response.text[:300]}") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    content = (data.get("message") or {}).get("content") or ""
    cleaned = _extract_json_text(content)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise OllamaParseError(f"Invalid JSON from local model: {exc}; preview={cleaned[:200]!r}") from exc

    prompt_tokens = int(data.get("prompt_eval_count") or max(1, (len(system_prompt) + len(user_prompt)) // 4))
    output_tokens = int(data.get("eval_count") or max(1, len(cleaned) // 4))
    return parsed, prompt_tokens, output_tokens, latency_ms, "ollama-http-localhost"
