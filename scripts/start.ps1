# Starts Nawi end to end on Windows: env files, database, migrations, pipeline (first time
# only), API and frontend. Equivalent of scripts/start.sh. Run from anywhere:
#
#   .\scripts\start.ps1               normal start (pipeline only if it never ran)
#   .\scripts\start.ps1 -Pipeline     force the pipeline to run again
#   .\scripts\start.ps1 -NoPipeline   never run the pipeline (demo data only)
#   .\scripts\start.ps1 -NoDb         skip Docker/PostGIS (demo mode, catalogue not saved)
#
# If PowerShell blocks the script (execution policy), run it like this instead:
#   powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
#
# Stop with Ctrl+C: it stops the API too. The database keeps running; stop it with
#   docker compose -f infra/docker-compose.yml down
param(
    [switch]$Pipeline,
    [switch]$NoPipeline,
    [switch]$NoDb
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$PipelineMode = 'auto'
$UseDb = $true
if ($Pipeline) { $PipelineMode = 'force' }
if ($NoPipeline) { $PipelineMode = 'never' }
if ($NoDb) { $UseDb = $false; $PipelineMode = 'never' }

$Marker = Join-Path $Root 'data\processed\.pipeline_done'

function Log([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Blue
}

# Runs a native command and stops the script if it fails (PowerShell does not do that by default).
function Run {
    $exe = $args[0]
    $rest = @()
    if ($args.Count -gt 1) { $rest = $args[1..($args.Count - 1)] }
    & $exe @rest
    if ($LASTEXITCODE -ne 0) {
        throw "'$exe $($rest -join ' ')' failed with exit code $LASTEXITCODE."
    }
}

foreach ($cmd in 'uv', 'node', 'npm') {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        Write-Error "Missing '$cmd'. See 'Requisitos' in README.md (open a new terminal after installing)."
    }
}

Log '1/5 Environment files'
if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    Write-Host 'Created .env'
}
if (-not (Test-Path 'frontend\.env')) {
    Copy-Item 'frontend\.env.example' 'frontend\.env'
    Write-Host 'Created frontend\.env'
}
if (-not (Select-String -Path '.env' -Pattern '^OPENAI_API_KEY=.+' -Quiet)) {
    Write-Host 'Note: OPENAI_API_KEY is empty in .env, the assistant will run in demo mode.'
}

if ($UseDb) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Error "Missing 'docker' (use -NoDb to skip)."
    }
    Log '2/5 Database (PostgreSQL + PostGIS). Docker Desktop must be running.'
    Run docker compose -f infra/docker-compose.yml --env-file .env up -d --wait
} else {
    Log '2/5 Database skipped (-NoDb)'
}

Log '3/5 Backend dependencies and migrations'
Set-Location (Join-Path $Root 'backend')
Run uv sync --group ml
if ($UseDb) { Run uv run nawi db upgrade }

if (($PipelineMode -eq 'force') -or (($PipelineMode -eq 'auto') -and -not (Test-Path $Marker))) {
    Log '3b/5 Pipeline (first run downloads ~900 MB, 10-30 min)'
    Run uv run nawi pipeline run
    New-Item -ItemType Directory -Force -Path (Split-Path $Marker) | Out-Null
    New-Item -ItemType File -Force -Path $Marker | Out-Null
} else {
    Write-Host 'Pipeline skipped (already ran; use -Pipeline to run it again).'
}

Log '4/5 Frontend dependencies'
Set-Location (Join-Path $Root 'frontend')
if (-not (Test-Path 'node_modules')) { Run npm install }

Log '5/5 Starting API (http://localhost:8000/docs) and frontend (http://localhost:5173)'
$Api = Start-Process -FilePath 'uv' -ArgumentList 'run', 'nawi', 'api' `
    -WorkingDirectory (Join-Path $Root 'backend') -NoNewWindow -PassThru

try {
    Run npm run dev
} finally {
    # /T also stops the Python process that uv launched.
    if ($Api -and -not $Api.HasExited) {
        & taskkill /PID $Api.Id /T /F 2>&1 | Out-Null
    }
}
