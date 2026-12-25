"""CivicLens API: the starting point of the server.

Run from the repo root with:  uvicorn backend.main:app --reload

This file only puts the pieces together. The work happens in:
    routes_reports.py   detect, create, list and show reports (public)
    routes_admin.py     status changes and duplicate decisions (admin only)
    routes_stats.py     numbers for the analytics page (public)
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend import config, routes_admin, routes_reports, routes_stats
from backend.db import create_tables
from backend.detector_onnx import load_model
from backend.errors import add_error_handlers

# One place to change the version number. /health reports it.
API_VERSION = "0.2.0"

# Logging instead of print(): every line gets a time, a level (INFO, WARNING,
# ERROR) and the name of the file it came from.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("civiclens")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Code before `yield` runs once, when the server starts."""
    create_tables()
    load_model()  # now, so that the first visitor does not have to wait for it

    if not config.ADMIN_TOKEN:
        logger.warning("ADMIN_TOKEN is not set: all admin routes will answer 401.")
    # Render sets the variable RENDER by itself. Its disk is wiped on restart.
    if os.getenv("RENDER") and config.DATABASE_URL.startswith("sqlite"):
        logger.warning("SQLite on Render: ALL REPORTS ARE LOST on restart. Set DATABASE_URL.")

    yield


# Create the app object. Uvicorn looks for this variable named "app".
app = FastAPI(title="CivicLens API", version=API_VERSION, lifespan=lifespan)
add_error_handlers(app)


@app.get("/health")
def health():
    """Tiny 'is the server alive?' check. FastAPI turns the dict into JSON."""
    return {"status": "ok", "service": "civiclens-api", "version": API_VERSION}


app.include_router(routes_reports.router)
app.include_router(routes_admin.router)
app.include_router(routes_stats.router)

# This MUST be the last line. A mount at "/" matches EVERY path, and FastAPI
# checks routes in the order they were added. If it came first, it would
# swallow /health and /api/v1/... and answer 404 "Not Found" for them.
app.mount("/", StaticFiles(directory=config.REPO_ROOT / "frontend", html=True), name="frontend")
