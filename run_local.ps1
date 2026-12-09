# Runs the whole app on this PC: local model (Ollama), local embeddings, corpus + keyless web search. No cloud AI.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File run_local.ps1
# Then open http://localhost:5173
param([string]$Model = "qwen3.5:4b", [switch]$Offline)

$root = $PSScriptRoot
$env:FC_LOCAL = "1"            # Ollama LLM + local embeddings, no rate limit, no Bedrock/Gemini
$env:USE_STUBS = "false"       # the real engine
$env:OLLAMA_MODEL = $Model
$env:PYTHONUTF8 = "1"
Remove-Item Env:STORE -ErrorAction SilentlyContinue   # in-memory jobs
# Web search (keyless DuckDuckGo from this PC) is ON; -Offline searches only the corpus on disk
if ($Offline) { $env:FC_WEB_SEARCH = "off" } else { Remove-Item Env:FC_WEB_SEARCH -ErrorAction SilentlyContinue }
# Ranking: local embeddings (nomic-embed-text). More passages per site so official pages aren't capped away.
$env:FC_MAX_PER_DOMAIN = "6"
$env:FC_RERANK_KEEP = "12"
$env:FC_MIN_RERANK = "0.45"
# A laptop doing web search + page downloads needs more time than the cloud defaults (12 s / 30 s)
$env:FC_RETRIEVAL_S = "40"
$env:FC_CLAIM_S = "150"
$have = (Invoke-RestMethod http://localhost:11434/api/tags).models.name
foreach ($m in @($Model, "nomic-embed-text:latest")) { if ($have -notcontains $m) { Write-Host "Pulling $m ..."; ollama pull $m } }

# warm the model so the first check is not slow
Start-Job { param($m) Invoke-RestMethod -Method Post -Uri http://localhost:11434/api/generate -Body (@{model=$m; prompt="ok"; stream=$false} | ConvertTo-Json) } -ArgumentList $Model | Out-Null

Start-Process -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","backend.api.app:app","--port","8000" -WorkingDirectory $root

$env:VITE_API_URL = "http://localhost:8000"
$env:VITE_USE_FIXTURES = "0"
Set-Location "$root\frontend"
npm run dev -- --port 5173 --open
