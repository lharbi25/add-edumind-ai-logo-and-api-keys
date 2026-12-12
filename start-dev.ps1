# EduMind AI development startup script (Block 0)
# Starts PostgreSQL, FastAPI backend, and Angular frontend.
# The production-ready single-command demo script will be finalized in Block 4.

$ErrorActionPreference = "Stop"
$ROOT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Definition
$DB_DIR = Join-Path $ROOT_DIR "database"
$BACKEND_DIR = Join-Path $ROOT_DIR "backend"
$FRONTEND_DIR = Join-Path $ROOT_DIR "frontend"

Write-Host "[1/4] Starting PostgreSQL..."
Set-Location $DB_DIR
docker compose up -d

# Wait for PostgreSQL to be ready
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $result = docker compose exec -T postgres pg_isready -U edumind -d edumind 2>$null
        if ($result -match "accepting") {
            $ready = $true
            break
        }
    } catch {}
    Start-Sleep -Seconds 1
}

if (-not $ready) {
    Write-Error "PostgreSQL failed to start. Check 'docker compose logs' in $DB_DIR"
    exit 1
}

Write-Host "[2/4] PostgreSQL is ready."

Write-Host "[3/4] Starting backend (FastAPI)..."
$backendJob = Start-Job -ScriptBlock {
    param($dir)
    Set-Location $dir
    uv run uvicorn backend.main:app --host 0.0.0.0 --port 8000
} -ArgumentList $BACKEND_DIR

Write-Host "[4/4] Starting frontend (Angular)..."
$frontendJob = Start-Job -ScriptBlock {
    param($dir)
    Set-Location $dir
    npx ng serve --host 0.0.0.0 --port 4200
} -ArgumentList $FRONTEND_DIR

Start-Sleep -Seconds 5

Write-Host ""
Write-Host "EduMind AI development stack is starting."
Write-Host "- Backend: http://localhost:8000/api/v1/health"
Write-Host "- Frontend: http://localhost:4200"
Write-Host "- Demo accounts:"
Write-Host "    admin@edumind.demo / demo-admin-48"
Write-Host "    teacher@edumind.demo / demo-teacher-48"
Write-Host "    student@edumind.demo / demo-student-48"
Write-Host ""
Write-Host "Press Ctrl+C to stop. Jobs are running in background."
Write-Host ""

# Keep the script alive while jobs run
try {
    while ($backendJob.State -eq "Running" -or $frontendJob.State -eq "Running") {
        Start-Sleep -Seconds 1
    }
} finally {
    Stop-Job $backendJob -ErrorAction SilentlyContinue
    Stop-Job $frontendJob -ErrorAction SilentlyContinue
    Remove-Job $backendJob -ErrorAction SilentlyContinue
    Remove-Job $frontendJob -ErrorAction SilentlyContinue
}
