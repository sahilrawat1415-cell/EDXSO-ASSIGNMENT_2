# Model, Library & Base Repository Licences

All models, runtime engines, Python packages, and JavaScript dependencies use permissive open-source licences (MIT, Apache-2.0, or BSD-3-Clause).

## 1. Base Fork & Runtime

| Component | Version / Tag | Licence | Notes |
|---|---|---|---|
| `ethanplusai/harvey` (base fork) | Tag `v0.3.0` (`e2632eb20ee2d4fb6fe04ae715a52f578acf9a37`) | **MIT** | Forked at `v0.3.0`; later `v0.4.0+` / `sellbird` tags changed to AGPL-3.0. |
| Ollama | `0.40.21` | **MIT** | Local model runner daemon & CLI (`127.0.0.1:11434`). |

## 2. Local AI Models

| Model | Role | Parameter Size | Licence | Source |
|---|---|---|---|---|
| `qwen3:4b` (default) | Local structured JSON LLM inference | 4B (4-bit quantized, ~2.5 GB) | **Apache-2.0** | Alibaba Qwen Team / Ollama library |
| `qwen3:1.7b` (minimal tier) | Low-RAM CPU laptops | 1.7B | **Apache-2.0** | Alibaba Qwen Team / Ollama library |
| `qwen3:8b` / `qwen3:14b` | High-performance / workstation tiers | 8B / 14B | **Apache-2.0** | Alibaba Qwen Team / Ollama library |
| `sentence-transformers/all-MiniLM-L6-v2` | Local 384-d semantic embeddings | ~90 MB | **Apache-2.0** | Sentence Transformers / Hugging Face |

## 3. Python Dependencies (Verified from Installed Package Metadata)

| Package | Version | Licence |
|---|---|---|
| `fastapi` | `0.141.1` | MIT |
| `uvicorn` | `0.52.4` | BSD-3-Clause |
| `aiosqlite` | `0.22.1` | MIT |
| `pydantic` | `2.13.5` | MIT |
| `httpx` | `0.28.1` | BSD-3-Clause |
| `pyyaml` | `6.0.3` | MIT |
| `python-dotenv` | `1.2.3` | BSD-3-Clause |
| `beautifulsoup4` | `4.15.0` | MIT |
| `playwright` | `1.65.3` | Apache-2.0 |
| `scrapy` | `2.20.0` | BSD-3-Clause |
| `sentence-transformers` | `6.0.1` | Apache-2.0 |
| `psutil` | `7.2.2` | BSD-3-Clause |
| `numpy` | `2.5.2` | BSD-3-Clause (with 0BSD/MIT/Zlib/CC0-1.0 components) |
| `torch` | `2.14.0` | Apache-2.0 (with BSD/BSL/MIT components) |
| `pytest` | `9.2.0` | MIT |
| `pytest-asyncio` | `1.5.0` | Apache-2.0 |

## 4. Frontend Dependencies (`frontend/package.json`)

| Package | Version | Licence |
|---|---|---|
| `react` | `19.3.1` | MIT |
| `react-dom` | `19.3.1` | MIT |
| `vite` | `6.4.6` | MIT |
| `@vitejs/plugin-react` | `4.7.0` | MIT |
| Vendored fonts (`Newsreader`, `Geist`, `Geist Mono`) | Preserved from Harvey `v0.3.0` | SIL Open Font License (OFL-1.1) |

## 5. Forbidden / Removed Dependencies

Zero paid or cloud LLM dependencies exist in `requirements.txt`, `pyproject.toml`, or `harvey/` imports (enforced by automated test `tests/test_gateway_allowlist.py`):
- Removed `harvey/codex.py`, Claude Code CLI subprocesses, `harvey/integrations/` (Instantly, Hunter, Reoon, ZeroBounce, Gmail/SMTP), and `harvey/collectors/discover.py` (DataForSEO, Serper).
- Zero `openai`, `anthropic`, `google-generativeai`, `cohere`, or `groq` imports anywhere in the codebase.
