#!/usr/bin/env bash
# Reset the EduMind AI database: recreate the schema and re-run the seed.
# Use before a demo to guarantee a reproducible state.
#
# Docker path (original): recreates the container and volume.
# No-Docker path: re-applies the schema + seed on the running user-space
# PostgreSQL cluster (schema uses IF NOT EXISTS + TRUNCATE so it is idempotent).

set -euo pipefail

DB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    echo "[1/2] Recreating PostgreSQL container and volume..."
    (cd "$DB_DIR" && docker compose down -v)
    echo "[2/2] Starting PostgreSQL (schema + seed are applied by Docker init scripts)..."
    (cd "$DB_DIR" && docker compose up -d --wait --wait-timeout 90)
    docker compose -f "$DB_DIR/docker-compose.yml" exec -T postgres psql -U edumind -d edumind -f /docker-entrypoint-initdb.d/03_knowledge_engine.sql >/dev/null 2>&1 || true
    docker compose -f "$DB_DIR/docker-compose.yml" exec -T postgres psql -U edumind -d edumind -f /docker-entrypoint-initdb.d/03b_supervisor.sql >/dev/null 2>&1 || true
    docker compose -f "$DB_DIR/docker-compose.yml" exec -T postgres psql -U edumind -d edumind -f /docker-entrypoint-initdb.d/04_supervisor.sql >/dev/null 2>&1 || true
    docker compose -f "$DB_DIR/docker-compose.yml" exec -T postgres psql -U edumind -d edumind \
        -c "SELECT COUNT(*) AS tables FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';"
    echo "Database reset complete."
    exit 0
fi

echo "Docker unavailable → resetting the user-space PostgreSQL cluster."
if [ -n "${EDUMIND_PGSERVER:-}" ] && [ -x "$EDUMIND_PGSERVER/bin/psql" ]; then
    PSQL=("$EDUMIND_PGSERVER/bin/psql" -h localhost -U edumind -d edumind)
else
    PG_CTL=$(find "$HOME" /usr /opt -maxdepth 8 -name pg_ctl -type f 2>/dev/null | head -1)
    if [ -z "$PG_CTL" ]; then
        echo "No local PostgreSQL found (install pgserver or postgresql-binaries, or start Docker)."
        exit 1
    fi
    PSQL=("$(dirname "$PG_CTL")/psql" -h localhost -U edumind -d edumind)
fi

"${PSQL[@]}" -f "$DB_DIR/init/01_baseline.sql" >/dev/null
"${PSQL[@]}" -f "$DB_DIR/init/02_seed.sql" >/dev/null
"${PSQL[@]}" -f "$DB_DIR/init/03_knowledge_engine.sql" >/dev/null 2>&1 || true
"${PSQL[@]}" -f "$DB_DIR/init/03b_supervisor.sql" >/dev/null 2>&1 || true
"${PSQL[@]}" -f "$DB_DIR/init/04_supervisor.sql" >/dev/null 2>&1 || true
"${PSQL[@]}" -c "SELECT
    (SELECT COUNT(*) FROM users) AS users,
    (SELECT COUNT(*) FROM rooms) AS rooms,
    (SELECT COUNT(*) FROM exams) AS exams,
    (SELECT COUNT(*) FROM exam_registrations) AS registrations,
    (SELECT COUNT(*) FROM proctoring_incidents) AS incidents;"
echo "Database reset complete."
