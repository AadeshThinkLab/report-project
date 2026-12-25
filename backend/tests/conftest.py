"""Shared set-up for all tests. pytest loads this file by itself.

A "fixture" is a helper that pytest runs before a test. A test asks for it by
writing its name as a parameter:  def test_something(client): ...
"""

import os

# These lines must run BEFORE anything from backend is imported, because
# config.py reads the environment on import. They keep the tests away from
# your real database, password and model.
os.environ["DATABASE_URL"] = "sqlite://"  # in memory, never a real file
os.environ["ADMIN_TOKEN"] = "test-token"
os.environ["MODEL_PATH"] = "models/no-such-model.onnx"

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from backend.db import get_session
from backend.main import app


@pytest.fixture
def session(tmp_path):
    """A session on a brand-new, empty database file, one for each test.

    tmp_path is a temporary folder that pytest makes for this test.
    """
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture
def client(session):
    """A pretend browser that talks to the app and uses the test database."""
    app.dependency_overrides[get_session] = lambda: session
    # raise_server_exceptions=False: a crash becomes a 500 answer, like in
    # real life, instead of stopping the test.
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()
