# Stage 1: Build React dashboard
FROM node:20-slim AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY frontend/ ./
RUN npm run build

# Stage 2: Self-contained Python + Ollama + FastAPI runtime (runs on Hugging Face Docker Spaces)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/user \
    PATH="/home/user/.local/bin:${PATH}" \
    HARVEY_DATA_DIR=/app/data \
    HARVEY_OLLAMA_HOST=http://127.0.0.1:11434 \
    HARVEY_MODEL=qwen3:1.7b \
    HARVEY_OLLAMA_TIMEOUT=240 \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    zstd \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Install Ollama binary (runs inside container on 127.0.0.1:11434)
RUN curl -fsSL https://ollama.com/install.sh | sh

RUN useradd -m -u 1000 user

WORKDIR /app

# Install CPU-only PyTorch first to avoid ~2.5 GB CUDA downloads on CPU Spaces
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=frontend-builder /frontend/dist ./frontend/dist

RUN pip install --no-cache-dir -e . --no-deps \
    && sed -i 's/\r$//' /app/docker/entrypoint.sh \
    && chmod +x /app/docker/entrypoint.sh \
    && mkdir -p /app/data /home/user/.cache/huggingface /home/user/.ollama \
    && chown -R user:user /app /home/user

USER user

# Pre-cache Sentence Transformers embeddings (all-MiniLM-L6-v2) and seed demo SQLite DB
RUN python -m harvey cache-embeddings && python -m harvey seed

# Pre-pull local Qwen3 model into the container image so inference works immediately at boot
RUN set -e; \
    OLLAMA_HOST=127.0.0.1:11434 ollama serve >/tmp/ollama-build.log 2>&1 & \
    PID=$!; \
    for i in $(seq 1 30); do \
      if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then break; fi; \
      sleep 1; \
    done; \
    ollama pull "${HARVEY_MODEL}"; \
    kill "$PID"; \
    wait "$PID" || true; \
    rm -f /tmp/ollama-build.log

EXPOSE 7860

ENTRYPOINT ["/app/docker/entrypoint.sh"]
