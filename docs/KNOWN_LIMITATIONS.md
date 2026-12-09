# Known Limitations & Scope Disclosures

1. **Email Sending & Calendar Booking Not Implemented:**
   - Outbound emails remain **drafts only** (`draft` / `approved` / `rejected`) in SQLite. No Gmail, SMTP, Instantly, or calendar API calls are made, and no fake send status is shown.
2. **Sample / Seed Prospect & Reply Data:**
   - `data/seed/prospects.csv` (26 companies), `data/seed/company_pages/*.html`, and `data/seed/replies.json` (18 sample replies) are fictional sample data prepared for reproducible offline demonstration and testing.
3. **Operations Requiring Internet Connectivity:**
   - Initial Python/Node package installation (`requirements.txt`, `npm install`).
   - Initial Ollama installation (`winget` / installer) and pulling local weights (`ollama pull qwen3:4b`).
   - First-time download of `sentence-transformers/all-MiniLM-L6-v2` (~90 MB) into the local Hugging Face cache.
   - Optional live scraping of new public prospect URLs (`Scrapy`, `BeautifulSoup`, `Playwright`).
   - Once installed and cached, all 8 core AI workflows run **100% offline**.
4. **Small Local Model Quality Tradeoffs:**
   - Running `qwen3:1.7b` or `qwen3:4b` locally yields deterministic JSON and solid classification, though long-form outbound copy is less nuanced than `qwen3:8b`/`qwen3:14b` or large commercial models.
5. **Cloud Deployment:**
   - Live public cloud hosting is intentionally omitted because free cloud tiers lack sufficient RAM/VRAM and persistent GPU runtime to run local Ollama inference without paid hosting or paid LLM APIs. Setup is fully reproducible locally via `scripts/setup.ps1` or `scripts/setup.sh`.
