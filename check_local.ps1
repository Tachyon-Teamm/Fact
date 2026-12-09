# Checks that the local setup works: Ollama running, model pulled, model answers, API up, a real check passes.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File check_local.ps1
param([string]$Model = "qwen3.5:4b", [string]$Api = "http://localhost:8000")

$ok = $true
function Pass($m) { Write-Host "[ OK ] $m" -ForegroundColor Green }
function Fail($m) { Write-Host "[FAIL] $m" -ForegroundColor Red; $script:ok = $false }

# 1. Ollama
try { $v = Invoke-RestMethod http://localhost:11434/api/version -TimeoutSec 3; Pass "Ollama running (v$($v.version))" }
catch { Fail "Ollama is not running. Start the Ollama app."; exit 1 }

# 2. Model pulled
$tags = (Invoke-RestMethod http://localhost:11434/api/tags).models.name
if ($tags -contains $Model) { Pass "Model $Model is pulled" } else { Fail "Model $Model missing. Run: ollama pull $Model" }
if ($tags -contains "nomic-embed-text:latest") { Pass "Embedding model nomic-embed-text is pulled" } else { Fail "Embedding model missing. Run: ollama pull nomic-embed-text" }

# 2b. Web search reachable from this PC
try { $null = Invoke-WebRequest -Method Post https://html.duckduckgo.com/html/ -Body @{q="who.int"} -UseBasicParsing -TimeoutSec 8; Pass "Web search (DuckDuckGo) reachable" }
catch { Write-Host "[WARN] Web search not reachable: checks will use the corpus on disk only" -ForegroundColor Yellow }

# 3. Model answers
try {
  $body = @{ model = $Model; stream = $false; think = $false; messages = @(@{ role = "user"; content = "Reply with the single word: ready" }) } | ConvertTo-Json -Depth 5
  $t = Measure-Command { $r = Invoke-RestMethod -Method Post http://localhost:11434/api/chat -Body $body -ContentType "application/json" -TimeoutSec 180 }
  Pass ("Model answered '{0}' in {1:N1}s" -f $r.message.content.Trim(), $t.TotalSeconds)
} catch { Fail "Model did not answer: $($_.Exception.Message)" }

# 4. API
try {
  $h = Invoke-RestMethod "$Api/health" -TimeoutSec 5
  if ($h.local -and $h.model_ready) { Pass "API up at $Api, local mode, model $($h.model) ready" }
  elseif (-not $h.local) { Fail "API at $Api is not in local mode. Start it with run_local.ps1" }
  else { Fail "API up but model $($h.model) not ready in Ollama" }
} catch { Fail "API not reachable at $Api. Start it with run_local.ps1" }

# 5. One real check end to end
if ($ok) {
  $req = @{ text = "HIV is spread by kisses, hugs or sharing food."; client_id = "00000000-0000-0000-0000-000000000000" } | ConvertTo-Json
  $job = Invoke-RestMethod -Method Post "$Api/check" -Body $req -ContentType "application/json"
  $deadline = (Get-Date).AddSeconds(180)
  do { Start-Sleep 2; $j = Invoke-RestMethod "$Api/jobs/$($job.job_id)" } while ($j.status -notin @("done", "error") -and (Get-Date) -lt $deadline)
  if ($j.status -eq "done") { Pass ("Test check finished: {0}" -f (($j.result.verdicts | ForEach-Object { $_.label }) -join ", ")) }
  else { Fail "Test check did not finish: $($j.status) $($j.error)" }
}

if ($ok) { Write-Host "`nAll good. Open the site and check the green 'Local model online' line." -ForegroundColor Green }
else { Write-Host "`nFix the [FAIL] lines above, then run this again." -ForegroundColor Yellow; exit 1 }
