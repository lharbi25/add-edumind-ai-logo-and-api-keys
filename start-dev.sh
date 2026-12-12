#!/usr/bin/env bash
# EduMind AI development startup script (Block 0)
# Starts PostgreSQL, FastAPI backend, and Angular frontend.
# The production-ready single-command demo script will be finalized in Block 4.

set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DB_DIR="$ROOT_DIR/database"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

echo "[1/4] Starting PostgreSQL..."
cd "$DB_DIR"
docker compose up -d

# Wait for PostgreSQL to be ready
for i in {1..30}; do
    if docker compose exec -T postgres pg_isready -U edumind -d edumind >/dev/null 2>&1; then
        echo "[2/4] PostgreSQL is ready."
        break
    fi
    sleep 1
done

if ! docker compose exec -T postgres pg_isready -U edumind -d edumind >/dev/null 2>&1; then
    echo "PostgreSQL failed to start. Check 'docker compose logs' in $DB_DIR"
    exit 1
fi

echo "[3/4] Starting backend (FastAPI)..."
cd "$BACKEND_DIR"
uv run uvicorn backend.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

echo "[4/4] Starting frontend (Angular)..."
cd "$FRONTEND_DIR"
npx ng serve --host 0.0.0.0 --port 4200 &
FRONTEND_PID=$!

# Wait a moment for services to initialize
sleep 5

echo ""
echo "EduMind AI development stack is starting."
echo "- Backend: http://localhost:8000/api/v1/health"
echo "- Frontend: http://localhost:4200"
echo "- Demo accounts:"
echo "    admin@edumind.demo / demo-admin-48"
echo "    teacher@edumind.demo / demo-teacher-48"
echo "    student@edumind.demo / demo-student-48"
echo ""
echo "Press Ctrl+C to stop all services."
echo ""

wait $BACKEND_PID $FRONTEND_PID
