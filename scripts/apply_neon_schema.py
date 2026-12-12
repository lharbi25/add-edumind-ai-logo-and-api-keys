"""Apply database/init/*.sql to the Postgres database in DATABASE_URL.

Usage (from the repo root):
    uv run --project backend python scripts/apply_neon_schema.py
"""
import os
import sys
from pathlib import Path

import psycopg

INIT_DIR = Path(__file__).resolve().parent.parent / "database" / "init"


def main() -> int:
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 1
    url = url.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url, autocommit=True) as conn:
        already = conn.execute(
            "SELECT to_regclass('public.users') IS NOT NULL"
        ).fetchone()[0]
        if already and "--force" not in sys.argv:
            print("Schema already present (users table exists); skipping. Use --force to re-run.")
            return 0
        for sql_file in sorted(INIT_DIR.glob("*.sql")):
            print(f"Applying {sql_file.name} ...")
            conn.execute(sql_file.read_text(encoding="utf-8"))
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
