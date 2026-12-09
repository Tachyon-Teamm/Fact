# Runs the whole app on this PC: local model (Ollama), local search (official corpus on disk), no cloud.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File run_local.ps1
# Then open http://localhost:5173
param([string]$Model = "qwen3.5:4b", [switch]$WebSearch)

$root = $PSScriptRoot
$env:FC_LOCAL = "1"            # Ollama LLM, lexical ranking, no rate limit, no cloud calls
$env:USE_STUBS = "false"       # the real engine
$env:OLLAMA_MODEL = $Model
$env:PYTHONUTF8 = "1"
Remove-Item Env:STORE -ErrorAction SilentlyContinue   # in-memory jobs
if ($WebSearch) { $env:FC_WEB_SEARCH = "ddg" } else { Remove-Item Env:FC_WEB_SEARCH -ErrorAction SilentlyContinue }

# warm the model so the first check is not slow
Start-Job { param($m) Invoke-RestMethod -Method Post -Uri http://localhost:11434/api/generate -Body (@{model=$m; prompt="ok"; stream=$false} | ConvertTo-Json) } -ArgumentList $Model | Out-Null

Start-Process -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","backend.api.app:app","--port","8000" -WorkingDirectory $root

$env:VITE_API_URL = "http://localhost:8000"
$env:VITE_USE_FIXTURES = "0"
Set-Location "$root\frontend"
npm run dev -- --port 5173 --open
