"""All settings in one place.

Every setting can be changed with an environment variable, so the same code
runs on your laptop and on Render without edits. If a variable is missing we
use a default that works on a laptop.

On your laptop, put the variables in a file called .env (copy .env.example).
.env holds secrets, so git ignores it.
"""

import os
from pathlib import Path

# python-dotenv is installed together with uvicorn[standard].
from dotenv import load_dotenv

# backend/config.py -> parent = backend/ -> parent = the repo root
REPO_ROOT = Path(__file__).resolve().parent.parent

# Copy the lines of .env into the environment (does nothing if there is no
# .env). Real environment variables win over .env.
load_dotenv(REPO_ROOT / ".env")


def fix_database_url(url: str) -> str:
    """Make a Postgres URL usable by the driver we installed (psycopg 3).

    Neon gives a URL that starts with postgresql:// (or postgres://).
    SQLAlchemy would then look for an older driver we don't have, so we
    name ours: postgresql+psycopg://
    """
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


# Where the data lives. Default: a SQLite file in the repo root.
# `or` (instead of a default inside getenv) also covers an empty value.
DATABASE_URL = fix_database_url(
    os.getenv("DATABASE_URL") or f"sqlite:///{REPO_ROOT / 'civiclens.db'}"
)

# The admin password. Empty means "nobody can use the admin routes", which is
# safer than shipping a default password that anyone can read on GitHub.
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")

# The trained model. A relative path is counted from the repo root.
MODEL_PATH = REPO_ROOT / (os.getenv("MODEL_PATH") or "models/best.onnx")

# Uploads bigger than this are refused with error 413.
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB") or 10)

# Boxes the model is less sure about than this (0-1) are thrown away.
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD") or 0.25)
