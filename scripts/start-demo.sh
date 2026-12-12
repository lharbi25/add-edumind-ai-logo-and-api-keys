#!/usr/bin/env bash
# EduMind AI — single-command startup (AC-T2).
#
# Starts PostgreSQL, applies the schema + seed, launches the FastAPI backend
# and the Angular frontend. Works with Docker when available and falls back
# to a user-space PostgreSQL 15 (pg_ctl from $PGSERVER_DIR) otherwise, so the
# demo never depends on Docker Desktop being installed or running.
#
# Usage:  bash scripts/start-demo.sh
# Stop with Ctrl+C; the PostgreSQL server keeps running (stop separately).

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_DIR="$ROOT_DIR/database"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
PGDATA_DIR="${EDUMIND_PGDATA:-$ROOT_DIR/pgdata}"
PG_LOG="$ROOT_DIR/postgres.log"

echo "[1/5] PostgreSQL"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    echo "  Using Docker PostgreSQL 15"
    (cd "$DB_DIR" && docker compose up -d)
    for _ in $(seq 1 30); do
        docker compose -f "$DB_DIR/docker-compose.yml" exec -T postgres pg_isready -U edumind -d edumind >/dev/null 2>&1 && break
        sleep 1
    done
    PGHOST=localhost; PGPORT=5432; PGUSER=edumind; PGPASSWORD=edumind
    PSQL=(docker compose -f "$DB_DIR/docker-compose.yml" exec -T postgres psql -U edumind -d edumind)
else
    echo "  Docker unavailable → user-space PostgreSQL 15"
    if [ -n "${EDUMIND_PGSERVER:-}" ] && [ -x "$EDUMIND_PGSERVER/bin/pg_ctl" ]; then
        PGBIN="$EDUMIND_PGSERVER/bin"
    else
        # Locate a pg_ctl from pgserver (pip) or postgresql-binaries (pip)
        CANDIDATES=$(find "$HOME" /usr /opt -maxdepth 8 -name pg_ctl -type f 2>/dev/null | head -3)
        if [ -z "$CANDIDATES" ]; then
            echo "  No local PostgreSQL found. Install one of:"
            echo "    pip install pgserver            (bundles PostgreSQL 16)"
            echo "    pip download postgresql-binaries  (full PG15 with extensions)"
            echo "  Or start Docker and re-run."
            exit 1
        fi
        PGBIN=$(dirname "$(echo "$CANDIDATES" | head -1)")
    fi

    if [ ! -f "$PGDATA_DIR/PG_VERSION" ]; then
        echo "  Initializing cluster at $PGDATA_DIR"
        "$PGBIN/initdb" -D "$PGDATA_DIR" -U edumind -E UTF8 -A trust
        "$PGBIN/psql" -h localhost -c "SELECT 1" >/dev/null 2>&1 || true
    fi
    # Start or reuse
    if ! "$PGBIN/pg_ctl" -D "$PGDATA_DIR" status >/dev/null 2>&1; then
        "$PGBIN/pg_ctl" -D "$PGDATA_DIR" -l "$PG_LOG" -o "-p 5432" start
    fi
    for _ in $(seq 1 20); do
        "$PGBIN/pg_isready" -h localhost -p 5432 >/dev/null 2>&1 && break
        sleep 1
    done
    PGHOST=localhost; PGPORT=5432; PGUSER=edumind; PGPASSWORD=edumind
    PSQL=("$PGBIN/psql" -h localhost -U edumind -d edumind)

    # Schema-level bootstrap when needed
    "$PSQL" -tc "SELECT 1 FROM pg_database WHERE datname='edumind'" | grep -q 1 || \
        "$PGBIN/createdb" -h localhost -U edumind edumind
    # uuid-ossp may be unavailable in minimal builds: shim uuid_generate_v4()
    # onto the native gen_random_uuid() (PostgreSQL 13+) so the schema loads.
    "${PSQL[@]}" -c "CREATE EXTENSION IF NOT EXISTS citext;" >/dev/null 2>&1 || true
    "${PSQL[@]}" -c "CREATE EXTENSION IF NOT EXISTS btree_gist;" >/dev/null 2>&1 || true
    "${PSQL[@]}" -c "CREATE OR REPLACE FUNCTION uuid_generate_v4() RETURNS uuid AS 'SELECT gen_random_uuid()' LANGUAGE sql;" >/dev/null 2>&1 || true
fi

echo "[2/5] Reset database (schema + reproducible seed)"
"${PSQL[@]}" -f "$DB_DIR/init/01_baseline.sql" >/dev/null
"${PSQL[@]}" -f "$DB_DIR/init/02_seed.sql" >/dev/null
echo "  Seed loaded: 132 users, 12 rooms, 6 courses, 3 exams, 180 registrations, 12 incidents"

echo "[3/5] Backend (FastAPI, LLM_MODE=offline)"
cd "$BACKEND_DIR"
[ -f .env ] || cp .env.example .env
if command -v uv >/dev/null 2>&1; then
    uv sync --quiet
    uv run uvicorn backend.main:app --host 0.0.0.0 --port 8000 > "$ROOT_DIR/backend.log" 2>&1 &
else
    python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 > "$ROOT_DIR/backend.log" 2>&1 &
fi
BACKEND_PID=$!
for _ in $(seq 1 30); do
    curl -s http://localhost:8000/api/v1/health >/dev/null 2>&1 && break
    sleep 1
done
curl -s http://localhost:8000/api/v1/health && echo

echo "[4/5] Frontend (Angular 18)"
cd "$FRONTEND_DIR"
[ -d node_modules ] || npm ci --no-audit --no-fund
npx ng serve --host 0.0.0.0 --port 4200 > "$ROOT_DIR/frontend.log" 2>&1 &
FRONTEND_PID=$!
for _ in $(seq 1 90); do
    curl -s -o /dev/null http://localhost:4200 >/dev/null 2>&1 && break
    sleep 2
done
echo "  http://localhost:4200"

echo "[5/5] Ready — demo accounts"
echo ""
echo "EduMind AI is running fully offline (LLM_MODE=offline; no API keys needed)."
echo "  Frontend : http://localhost:4200"
echo "  Backend  : http://localhost:8000/api/v1/health"
echo "  Admin    : admin@edumind.demo / demo-admin-48"
echo "  Teacher  : teacher@edumind.demo / demo-teacher-48"
echo "  Student  : student@edumind.demo / demo-student-48"
echo ""
echo "Press Ctrl+C to stop the app servers."

trap 'kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true' INT TERM
wait $BACKEND_PID $FRONTEND_PID
