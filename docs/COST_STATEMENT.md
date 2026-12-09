# Cost & Dependency Statement

## 1. Zero-Cost Assertion

Harvey Local operates at **\$0.00** (zero) ongoing API, LLM, enrichment, or delivery cost:

- **Zero paid AI APIs:** No OpenAI, Anthropic, Claude Code CLI, OpenAI Codex CLI, Google Gemini, Cohere, Groq, Perplexity, HuggingFace hosted Inference API, or OpenRouter accounts, keys, or SDKs are used or required.
- **Zero paid GTM / enrichment / delivery SaaS:** Original Harvey `v0.3.0` integrations for Instantly.ai, Hunter.io, Reoon, ZeroBounce, DataForSEO, Serper.dev, and Gmail/SMTP automation (`harvey/integrations/`, `harvey/collectors/discover.py`) have been completely removed.
- **100% local compute:** Text generation runs locally via **Ollama (`qwen3:4b` / `qwen3:1.7b` / `qwen3:8b` / `qwen3:14b`)** and semantic similarity runs locally via **Sentence Transformers (`all-MiniLM-L6-v2`)**.

---

## 2. Verification Guarantees

1. **Runtime Localhost Allowlist:** `harvey/local_ai/ollama_client.py` validates every Ollama host URL against `{"127.0.0.1", "localhost", "::1"}`, sets `trust_env=False` in `httpx` so OS HTTP proxies cannot redirect local calls externally, and blocks external host configuration with `ExternalHostForbidden` (verified in `tests/test_gateway_allowlist.py`).
2. **Codebase Dependency Guard:** `tests/test_gateway_allowlist.py` inspects `requirements.txt`, `pyproject.toml`, and every Python file under `harvey/` to ensure no forbidden cloud SDK (`openai`, `anthropic`, `google-generativeai`, `groq`, `cohere`, `codex`) is declared or imported.
3. **Full Inference Audit Trail:** Every LLM call is recorded in SQLite table `inference_log` and mirrored to `data/logs/inference.jsonl`, viewable in real time on the **System & Logs** UI tab and via `GET /api/system/logs`.

---

## 3. Complete Dependency Inventory

- **Runtime & Models:** Ollama (`MIT`), Qwen3 (`Apache-2.0`), `sentence-transformers/all-MiniLM-L6-v2` (`Apache-2.0`) — see [`LICENCES.md`](LICENCES.md).
- **Backend Python (`pyproject.toml`):** `fastapi`, `uvicorn`, `aiosqlite`, `pydantic`, `httpx`, `pyyaml`, `python-dotenv`, `beautifulsoup4`, `playwright`, `scrapy`, `sentence-transformers`, `psutil`, `numpy`, plus dev test tools `pytest` and `pytest-asyncio`.
- **Frontend Node (`frontend/package.json`):** `react`, `react-dom`, `vite`, `@vitejs/plugin-react` (`MIT`), plus vendored fonts (`Newsreader`, `Geist`, `Geist Mono`, `OFL-1.1`).
- **Storage:** Embedded **SQLite** database (`data/harvey_local.db`), zero external database hosting costs.
