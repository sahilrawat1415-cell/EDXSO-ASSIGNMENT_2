# Harvey Local — Offline Multi-Product AI Sales Agent

Forked from [`ethanplusai/harvey`](https://github.com/ethanplusai/harvey) at MIT-licensed tag **`v0.3.0`** (`e2632eb20ee2d4fb6fe04ae715a52f578acf9a37`) and converted into a **100% local, zero-cost, multi-product AI sales agent** running on **Ollama**, **Qwen3**, **Sentence Transformers**, **SQLite**, **FastAPI**, and **React**.

- **Zero paid/cloud LLM APIs:** No OpenAI, Anthropic, Claude Code, Codex, Gemini, or paid enrichment SDKs. All model requests route strictly through `harvey/local_ai/gateway.py` -> `http://127.0.0.1:11434` (or `ollama` CLI).
- **Offline-capable:** After initial install and model pull (`qwen3:4b` + `all-MiniLM-L6-v2`), disconnect the internet and run all 8 core AI workflows.
- **Hardware-aware & resilient:** Detects CPU/RAM/GPU via `psutil` + `nvidia-smi`, recommends a suitable Qwen3 model tier, and when Ollama is unavailable, returns HTTP `503`, queues AI tasks in SQLite for automatic recovery, and keeps deterministic `rule-based` features operational.

---

## Submission Links & Deployment

- **GitHub Repository:** https://github.com/sahilrawat1415-cell/EDXSO-ASSIGNMENT_2
- **Demo Video Walkthrough (8m 46s):** https://drive.google.com/file/d/1BoIMEuBvKk8L7mvihRMcslaEREL6qNTw/view?usp=sharing
- **Live Deployed URL (Cloudflare Tunnel -> Self-Hosted Ollama `qwen3:4b`):** https://carefully-populations-ecological-committees.trycloudflare.com *(active whenever the host laptop runs `ollama serve`, `harvey dashboard`, and `cloudflared`; zero cloud AI fallback)*
- **Cloudflare Worker Deployment (`harvey-local`):** https://harvey-local.harvey-sahil.workers.dev *(deployed on Cloudflare Workers to proxy the tunnel and render a self-hosted offline status page when the host machine is asleep; note some regional ISPs block `*.workers.dev` TLS handshakes while `trycloudflare.com` resolves cleanly)*
- **Localhost URL:** `http://127.0.0.1:5555` *(preserved v0.3.0 UI at `/legacy`)*

Per Assignment 2's strict zero-cloud-AI rule (*"All inference must happen on the user's computer or their own self-hosted hardware"*), Harvey Local runs `qwen3:4b` (2.5 GB) + `all-MiniLM-L6-v2` directly on your machine instead of calling any hosted cloud inference endpoint. To re-open the Cloudflare tunnel after a reboot while `harvey dashboard` runs:
```powershell
& "$env:LOCALAPPDATA\Programs\cloudflared\cloudflared.exe" tunnel --url http://127.0.0.1:5555
```

---

## Quick Start (Local Setup)

### Windows (PowerShell)
```powershell
.\scripts\setup.ps1
.\.venv\Scripts\python.exe -m harvey dashboard
```

### macOS / Linux
```bash
./scripts/setup.sh
python -m harvey dashboard
```

Open **`http://127.0.0.1:5555`** in your browser.

*(Developer hot-reload mode: run `python -m harvey dashboard` on `:5555` and `cd frontend && npm run dev` on `:5173`.)*

---

## CLI Commands

```powershell
# Detect RAM / CPU / GPU and recommended Qwen3 tier
.venv\Scripts\python.exe -m harvey hardware

# Check Ollama daemon + installed CLI models
.venv\Scripts\python.exe -m harvey status

# Pull recommended model using the Ollama CLI
.venv\Scripts\python.exe -m harvey pull-model

# Load offline demo company, 3 products, and 26 prospects into SQLite
.venv\Scripts\python.exe -m harvey seed

# Run the full 8-step local AI workflow from CLI
.venv\Scripts\python.exe -m harvey run-pipeline --limit 4 --emails 3 --replies 6

# Verify 0 non-localhost outbound sockets across all 8 workflows
.venv\Scripts\python.exe scripts/offline_check.py
```

---

## The 8 Offline AI Workflows

1. **Business Profile Generation** (`harvey/agents/business_profile.py`)
2. **Product-Specific ICP Generation** (`harvey/agents/icp.py`)
3. **Prospect Research from Local Data** (`harvey/agents/research.py`)
4. **Buying-Signal Classification** (`harvey/agents/signals.py`)
5. **Problem Statement Generation** (`harvey/agents/problems.py`)
6. **Personalised Email Drafts** (`harvey/agents/outreach.py`) *(draft-only; email sending not implemented)*
7. **Hybrid Prospect Scoring** (`harvey/agents/scoring.py`) *(Sentence Transformers semantic fit + signal intent + bounded LLM calibration)*
8. **Reply Classification** (`harvey/agents/replies.py`)

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Licences](docs/LICENCES.md)
- [Hardware & Model Selection](docs/HARDWARE.md)
- [Offline Acceptance Test](docs/OFFLINE_TEST.md)
- [Cost & Dependency Statement](docs/COST_STATEMENT.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
