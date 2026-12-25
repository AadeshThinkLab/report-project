"""The database connection.

SQLModel lets us use Python classes instead of writing most of the SQL.
The same code talks to SQLite (a file on the laptop) or Postgres (Neon),
depending only on DATABASE_URL.
"""

from sqlmodel import Session, SQLModel, create_engine

# Importing models registers our tables with SQLModel, so create_tables()
# below knows about them. (noqa = "yes, this unused import is on purpose")
from backend import models  # noqa: F401
from backend.config import DATABASE_URL

if DATABASE_URL.startswith("sqlite"):
    # FastAPI answers requests in several threads. By default SQLite refuses
    # to be used from a different thread than the one that opened it.
    connect_args = {"check_same_thread": False}
else:
    # Neon puts a "connection pooler" in front of Postgres, which can clash
    # with psycopg's prepared statements. None switches those off.
    connect_args = {"prepare_threshold": None}

# The engine manages the connections. pool_pre_ping tests a connection before
# using it, because Neon closes idle ones.
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)


def create_tables() -> None:
    """Create any table that does not exist yet. Existing data is kept."""
    SQLModel.metadata.create_all(engine)


def get_session():
    """Give one request its own database session, and close it afterwards.

    Routes ask for it with Depends(get_session). The tests replace this
    function to use a temporary database.
    """
    # expire_on_commit=False: keep the values in memory after a commit, so we
    # don't have to load the photo from the database again.
    with Session(engine, expire_on_commit=False) as session:
        yield session
