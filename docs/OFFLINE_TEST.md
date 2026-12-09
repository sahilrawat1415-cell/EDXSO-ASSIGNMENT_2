# Offline Acceptance Test Report

This document records the methodology and verified results of running Harvey Local with **all non-localhost outbound sockets blocked** and **Hugging Face / Sentence Transformers forced into local-cache-only mode**.

---

## 1. Test Methodology

Automated verification is implemented in [`scripts/offline_check.py`](../scripts/offline_check.py) and enforces strict offline isolation:

1. Sets `HF_HUB_OFFLINE=1` and `HARVEY_OFFLINE_EMBEDDINGS=1` before importing application modules so `sentence-transformers/all-MiniLM-L6-v2` loads exclusively from the local disk cache (`local_files_only=True`).
2. Monkey-patches `socket.create_connection` to intercept **every** TCP socket dial in the process and raise `RuntimeError("OFFLINE VIOLATION: ...")` if any destination host is not in `{"127.0.0.1", "localhost", "::1"}`.
3. Initializes a clean temporary SQLite database, loads the bundled offline seed dataset (`harvey.research.importer.load_seed_dataset`: 1 demo company + 2 local HTML product pages, 3 products, 26 prospects from `data/seed/prospects.csv`, and 18 replies from `data/seed/replies.json`), and executes `harvey.agents.runner.run_full_pipeline` (`prospect_limit=2, email_limit=2, reply_limit=3`) through `LocalAIGateway`.
4. Captures the pipeline summary to [`docs/evidence/offline_summary.json`](evidence/offline_summary.json) and the complete inference telemetry ledger to [`docs/evidence/offline_inference_sample.jsonl`](evidence/offline_inference_sample.jsonl).

To re-run the offline verification yourself (with `ollama serve` running locally and Wi-Fi/internet optionally disabled):

```powershell
.venv\Scripts\python.exe scripts/offline_check.py
```

---

## 2. Verified Environment & Results

- **Model Runtime:** Local Ollama `0.40.21` listening on `http://127.0.0.1:11434` (`qwen3:4b`, quantized ~2.5 GB, running on NVIDIA GeForce RTX 3050 6GB Laptop GPU)
- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (local cache, offline)
- **Observed Outbound Hosts (`socket.create_connection`):** `127.0.0.1:11434` only
- **Non-Localhost Outbound Connections:** **`0`**
- **Total Logged Inference Calls:** **`29` / `29` succeeded (`ok: true`, `error: ""`)**

### Pipeline Output Summary ([`docs/evidence/offline_summary.json`](evidence/offline_summary.json))

| Metric | Verified Count |
|---|---|
| `products_processed` | `3` |
| `icps_generated` | `3` |
| `prospects_processed` | `2` |
| `research_rows` | `6` |
| `signals_classified` | `18` |
| `scores_computed` | `6` |
| `problems_generated` | `2` |
| `emails_generated` | `2` |
| `replies_classified` | `3` |

### Inference Calls by Workflow ([`docs/evidence/offline_inference_sample.jsonl`](evidence/offline_inference_sample.jsonl))

| Workflow (`task`) | Calls | Model / Host | Prompt Tokens | Output Tokens | Latency Range (ms) | Status |
|---|---|---|---|---|---|---|
| `business_profile` | 1 | `qwen3:4b` @ `http://127.0.0.1:11434` | 402 | 223 | 10,368 ms | `ok: true` |
| `product_icp` | 3 | `qwen3:4b` @ `http://127.0.0.1:11434` | 339–342 | 241–259 | 5,470–5,813 ms | `ok: true` |
| `prospect_research` | 6 | `qwen3:4b` @ `http://127.0.0.1:11434` | 235–260 | 88–135 | 2,241–3,356 ms | `ok: true` |
| `buying_signals` | 6 | `qwen3:4b` @ `http://127.0.0.1:11434` | 393–441 | 163–238 | 3,837–5,453 ms | `ok: true` |
| `prospect_scoring` | 6 | `qwen3:4b` @ `http://127.0.0.1:11434` | 351–424 | 71–162 | 2,002–3,875 ms | `ok: true` |
| `problem_statement` | 2 | `qwen3:4b` @ `http://127.0.0.1:11434` | 234–269 | 47–92 | 1,473–2,669 ms | `ok: true` |
| `personalised_email` | 2 | `qwen3:4b` @ `http://127.0.0.1:11434` | 349–429 | 147–178 | 3,631–4,400 ms | `ok: true` |
| `reply_classification` | 3 | `qwen3:4b` @ `http://127.0.0.1:11434` | 415–437 | 59–63 | 1,621–1,937 ms | `ok: true` |

*(Recent Ollama runtime timing telemetry also observed `821.65 tokens/s` prompt evaluation and `46.31 tokens/s` token generation on the warm `qwen3:4b` GPU slot.)*

---

## 3. Manual Airplane-Mode / Ollama-Down Verification Checklist

1. Disconnect Wi-Fi / Ethernet.
2. Start `ollama serve` and `python -m harvey dashboard`, open `http://127.0.0.1:5555`, load seed data, and run the pipeline across all tabs (**Profile & ICP** -> **Prospects** -> **Research & Signals** -> **Pipeline** -> **Outreach** -> **Replies**).
3. Stop `ollama serve` mid-demo -> verify the red **Local Ollama unavailable — zero cloud fallback active.** banner appears, `POST /api/pipeline/run-all` returns HTTP `503` without cloud fallback, queued work persists in **System & Logs** (`task_queue`), and deterministic **Rule-Based Fallback** tools continue functioning.
4. Restart `ollama serve` -> verify queued tasks automatically drain via `harvey/queue/worker.py` and inference logs append with `host = "http://127.0.0.1:11434"`.
