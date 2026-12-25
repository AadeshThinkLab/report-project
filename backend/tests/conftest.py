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

from copy import deepcopy
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session, SQLModel, create_engine

from backend import routes_reports
from backend.db import get_session
from backend.main import app


@pytest.fixture
def test_engine(tmp_path):
    """A brand-new, empty database file for each test.

    tmp_path is a temporary folder that pytest makes for this test.
    """
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(test_engine):
    """For tests that want to look into the database, or change it, directly."""
    with Session(test_engine) as session:
        yield session


@pytest.fixture
def client(test_engine):
    """A pretend browser that talks to the app and uses the test database."""

    def get_test_session():
        # A new session for every request, like in the real app. This way the
        # tests notice if a route forgets session.commit().
        with Session(test_engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---------- Helpers for tests that need photos and reports ----------
ADMIN = {"X-Admin-Token": "test-token"}


def make_photo(seed: int = 0) -> bytes:
    """A small JPEG with big random blocks. The same seed = the same photo."""
    blocks = np.random.default_rng(seed).integers(0, 255, (8, 8, 3), dtype=np.uint8)
    file = BytesIO()
    Image.fromarray(blocks).resize((320, 240), Image.Resampling.NEAREST).save(file, "JPEG")
    return file.getvalue()


@pytest.fixture
def fake_ai(monkeypatch):
    """Decide what the "AI" finds, because the tests have no real model.

        fake_ai(("pothole", 0.9, 0.10))   one pothole, 90% sure, 10% of photo
        fake_ai()                         finds nothing
    """

    def set_result(*found):
        detections = [
            {"category": c, "confidence": conf, "box": [10, 20, 110, 120], "area_ratio": area}
            for c, conf, area in found
        ]
        # A fresh copy every time, because the detect route changes the boxes.
        monkeypatch.setattr(routes_reports, "detect", lambda pixels: deepcopy(detections))

    return set_result


@pytest.fixture
def create(client, fake_ai):
    """Create a report through the API:  create(latitude=30.9, main_road=True)"""
    fake_ai(("pothole", 0.9, 0.10))

    def create_report(photo_seed=0, expect=201, **fields):
        data = {"latitude": 30.9, "longitude": 75.85, "location_source": "map"} | fields
        files = {"image": ("photo.jpg", make_photo(photo_seed), "image/jpeg")}
        response = client.post("/api/v1/reports", data=data, files=files)
        assert response.status_code == expect, response.text
        return response.json()

    return create_report
