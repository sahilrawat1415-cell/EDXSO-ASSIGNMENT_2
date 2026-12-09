#!/usr/bin/env bash
set -euo pipefail

echo "=== Harvey Local Setup ==="
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install -e . --no-deps

echo "Installing Playwright Chromium (for optional online JS-page research)..."
python -m playwright install chromium || true

if ! command -v ollama >/dev/null 2>&1; then
  echo "Install Ollama from https://ollama.com/download and start 'ollama serve' before continuing."
  exit 1
fi

if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "Starting 'ollama serve' in background..."
  nohup ollama serve >/tmp/harvey-ollama.log 2>&1 &
  sleep 3
fi

python -m harvey pull-model
python -m harvey cache-embeddings
python -m harvey seed

(cd frontend && npm install && npm run build)
echo "Setup complete! Run: python -m harvey dashboard"
