# Reproducible local setup script for Windows PowerShell
$ErrorActionPreference = "Stop"

Write-Host "=== Harvey Local Setup ==="
python -m venv .venv --system-site-packages
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".venv\Scripts\python.exe" -m pip install -e . --no-deps

Write-Host "Caching Playwright Chromium (for optional online JS-page research)..."
try {
    & ".venv\Scripts\python.exe" -m playwright install chromium
} catch {
    Write-Warning "Playwright Chromium install failed or offline; BeautifulSoup4 + Scrapy remain active."
}

Write-Host "Checking Ollama CLI..."
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) { $ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
if (-not (Test-Path $ollama)) {
    Write-Host "Ollama not found. Installing via winget..."
    winget install --id Ollama.Ollama --silent --accept-package-agreements --accept-source-agreements
    $ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
}

Write-Host "Checking local Ollama daemon & pulling recommended Qwen3 model..."
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2
} catch {
    Write-Host "Starting local 'ollama serve' in background..."
    Start-Process -FilePath $ollama -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 3
}
& ".venv\Scripts\python.exe" -m harvey pull-model

Write-Host "Caching Sentence Transformers (all-MiniLM-L6-v2) for offline use..."
& ".venv\Scripts\python.exe" -m harvey cache-embeddings

Write-Host "Loading offline seed data into SQLite..."
& ".venv\Scripts\python.exe" -m harvey seed

Write-Host "Building React dashboard..."
Push-Location frontend
npm install
npm run build
Pop-Location

Write-Host "Setup complete! Start with: .venv\Scripts\python.exe -m harvey dashboard"
