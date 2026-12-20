"""CivicLens API - Day 1 starter.

Run from the repo root with:  uvicorn backend.main:app --reload
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

# One place to change the version number. /health reports it.
API_VERSION = "0.1.0"

# Create the app object. Uvicorn looks for this variable named "app".
app = FastAPI(title="CivicLens API", version=API_VERSION)

# Find the frontend folder relative to THIS file, so it works no matter
# which folder you start the server from.
# __file__ = backend/main.py -> parent = backend/ -> parent = repo root
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/health")
def health():
    """Tiny 'is the server alive?' check. FastAPI turns the dict into JSON."""
    return {"status": "ok", "service": "civiclens-api", "version": API_VERSION}


# Future API routes go ABOVE this line, under /api/v1/...

# This MUST be the last line. A mount at "/" matches EVERY path, and FastAPI
# checks routes in the order they were added. If it came first, it would
# swallow /health and /api/v1/... and answer 404 "Not Found" for them.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
