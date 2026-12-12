"""Vercel serverless entrypoint that serves the FastAPI backend under /api."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend" / "src"))

# Vercel functions only allow writes under /tmp.
os.environ.setdefault("EDUMIND_STORAGE_ROOT", "/tmp/edumind-storage")

from backend.main import app  # noqa: E402

__all__ = ["app"]
