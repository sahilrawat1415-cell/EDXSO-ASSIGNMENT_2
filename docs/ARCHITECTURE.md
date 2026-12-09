# Architecture — Harvey Local Multi-Product AI Sales Agent

## 1. Two-Zone Separation (Zero-Cost & Offline Compliance)

The codebase enforces a strict boundary between **local AI inference** and **optional public-web collection**:

1. **Local AI Zone (`harvey/local_ai/`) — Zero Internet Required**
   - `ollama_client.py`: All LLM requests pass through `validate_local_host()`, which accepts only `localhost`, `127.0.0.1`, or `::1` and disables proxy inheritance (`trust_env=False`). Any non-local hostname raises `ExternalHostForbidden`.
   - Supports both local HTTP (`http://127.0.0.1:11434/api/chat` with native JSON-schema enforcement and token accounting) and the `ollama` CLI (`ollama list`, `ollama pull`, and `HARVEY_OLLAMA_TRANSPORT=ollama-cli` via `ollama run`).
   - `gateway.py`: Single choke point (`LocalAIGateway.run_structured`) for all 8 workflow agents. Validates output against Pydantic schemas (`schemas.py`), retries once on malformed JSON, and appends an audit record to both SQLite (`inference_log`) and `data/logs/inference.jsonl`.
   - `embeddings.py`: Uses local Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`) with `local_files_only=True` check first so cached weights run completely offline.
   - `hardware.py`: Probes RAM (`psutil`), CPU cores, and NVIDIA VRAM (`nvidia-smi`) or Apple Silicon to select `minimal` (`qwen3:1.7b`), `standard` (`qwen3:4b`), `high_performance` (`qwen3:8b`), or `workstation` (`qwen3:14b`).

2. **Public Web Research Zone (`harvey/research/`) — Zero AI Calls**
   - `importer.py`: Loads offline sample data (`config/sample_company.yaml`, `data/seed/company_pages/*.html`, `data/seed/prospects.csv`, `data/seed/replies.json`) and user-uploaded CSV/JSON rows directly into SQLite.
   - `scraper.py` (BeautifulSoup4 + `httpx`), `scrapy_spider.py` (Scrapy spider), and `playwright_fetch.py` (Playwright headless Chromium): optional online-only collectors that extract clean text and deterministic tech-stack signatures (`harvey/rules/tech_detect.py`) into SQLite without calling any model.

## 2. Multi-Product Workflow Pipeline (`harvey/agents/`)

1. **Business Profile (`business_profile.py`)** — Synthesizes seller summary, value propositions, industries, and differentiators from local company info & saved HTML pages.
2. **Product-Specific ICP (`icp.py`)** — Generates a dedicated ICP per product and stores its `float32` Sentence Transformer embedding in SQLite.
3. **Prospect Research (`research.py`)** — Summarizes saved prospect text, tech hints, events, and pain clues per `(prospect, product)` pair.
4. **Buying-Signal Classification (`signals.py`)** — Classifies each ICP buying signal as `present` / `absent` with verbatim evidence quotes and confidence.
5. **Problem Statement (`problems.py`)** — Generates a grounded 1–2 sentence pain statement connecting prospect evidence to product capabilities.
6. **Personalised Outreach (`outreach.py`)** — Drafts a `<= 120` word personalised cold email (strictly draft-only; never fakes sending).
7. **Hybrid Prospect Scoring (`scoring.py`)** — Combines Sentence Transformer cosine similarity + ICP industry/size/role rules (`fit_score` `0–50`), weighted detected signals (`intent_score` `0–50`), and a bounded LLM adjustment (`[-10, +10]`) with rationale, ranking best-fit product per prospect (`A`/`B`/`C`).
8. **Reply Classification (`replies.py`)** — Classifies replies into `interested`, `objection`, `not_now`, `unsubscribe`, `out_of_office`, or `referral`, with sentiment and next action.

## 3. Failure Handling & Task Queue (`harvey/queue/worker.py`, `harvey/rules/`)

- Before every inference call, `check_health()` pings `GET http://127.0.0.1:11434/api/tags` with a 2-second timeout.
- If Ollama is stopped or the model is missing, `LocalModelUnavailable` is raised immediately—there is **no** fallback to any cloud provider.
- FastAPI returns HTTP `503`, displays a persistent red banner in the React UI, and enqueues the requested job into SQLite `task_queue`.
- A background `QueueWorker` polls every 30 seconds (plus manual `POST /api/queue/drain`) and drains queued tasks automatically up to 3 attempts when Ollama returns.
- Deterministic non-LLM workflows (browsing, CSV import, tech-stack detection, TF-IDF keyword research, regex signal matching, formula scoring, and keyword reply tags) remain operational and are explicitly labelled `rule-based fallback`.

## 4. Frontend (`frontend/` + preserved `harvey/web/`)

- **Primary Dashboard:** Fresh React 19 + Vite SPA in `frontend/` replicating Harvey `v0.3.0`'s warm paper / warm charcoal editorial aesthetic, tabular figures, Decisions Desk outreach review, and vendored offline fonts (`Newsreader`, `Geist`, `Geist Mono`). Built into `frontend/dist/` and served offline by FastAPI (`harvey/dashboard.py`).
- **Original UI Preserved:** Harvey `v0.3.0`'s original `harvey/web/` files are preserved unmodified as visual reference (`/legacy`).
