# Reset the EduMind AI database on Windows: drop the volume, recreate the
# schema and re-run the seed scripts. Use before a demo for a reproducible state.
$ErrorActionPreference = "Stop"
$DB_DIR = Split-Path -Parent $MyInvocation.MyCommand.Definition

Write-Host "[1/2] Recreating PostgreSQL container and volume..."
Set-Location $DB_DIR
docker compose down -v

Write-Host "[2/2] Starting PostgreSQL (schema + seed are applied by Docker init scripts)..."
docker compose up -d --wait --wait-timeout 90

Write-Host -NoNewline "Waiting for PostgreSQL"
for ($i = 0; $i -lt 30; $i++) {
    docker compose exec -T postgres psql -U edumind -d edumind -c "SELECT 1" *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host " ready."
        break
    }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 1
}

docker compose exec -T postgres psql -U edumind -d edumind -c "SELECT COUNT(*) AS tables FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';"
Write-Host "Database reset complete."
