#!/usr/bin/env bash
set -euo pipefail

export HARVEY_DATA_DIR="${HARVEY_DATA_DIR:-/app/data}"
export HARVEY_DB_PATH="${HARVEY_DB_PATH:-$HARVEY_DATA_DIR/harvey_local.db}"
export HARVEY_OLLAMA_HOST="${HARVEY_OLLAMA_HOST:-http://127.0.0.1:11434}"
export HARVEY_MODEL="${HARVEY_MODEL:-qwen3:1.7b}"
export HARVEY_DASHBOARD_PORT="${PORT:-7860}"

mkdir -p "$HARVEY_DATA_DIR/logs"

echo "Starting local Ollama daemon on 127.0.0.1:11434..."
OLLAMA_HOST=127.0.0.1:11434 ollama serve >"$HARVEY_DATA_DIR/logs/ollama.log" 2>&1 &
OLLAMA_PID=$!

cleanup() {
    kill "$OLLAMA_PID" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

for i in $(seq 1 30); do
    if curl -sf "http://127.0.0.1:11434/api/tags" >/dev/null 2>&1; then
        echo "Ollama daemon is ready."
        break
    fi
    sleep 1
done

if [ ! -f "$HARVEY_DB_PATH" ]; then
    echo "Initializing and seeding SQLite database..."
    python -m harvey seed
fi

echo "Starting Harvey Local dashboard on 0.0.0.0:${HARVEY_DASHBOARD_PORT}..."
exec python -m harvey dashboard --host 0.0.0.0 --port "${HARVEY_DASHBOARD_PORT}"
