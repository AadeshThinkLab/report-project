"""Tests for the public report routes."""

import base64
import re
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import photos, routes_reports
from backend.main import app
from backend.tests.conftest import make_photo


def send_photo(client, data: bytes):
    return client.post("/api/v1/detect", files={"image": ("photo.jpg", data, "image/jpeg")})


# ---------- Detect ----------
def test_detect_answer(client, fake_ai):
    fake_ai(("pothole", 0.91, 0.13), ("crack", 0.4, 0.02))
    answer = send_photo(client, make_photo()).json()

    assert set(answer) == {
        "detections", "annotated_image", "image_width", "image_height", "gps", "needs_verification",
    }
    assert answer["detections"][0] == {
        "category": "pothole", "confidence": 0.91, "box": [10, 20, 110, 120], "area_ratio": 0.13,
    }
    assert (answer["image_width"], answer["image_height"]) == (320, 240)
    assert answer["gps"] is None
    assert answer["needs_verification"] is False
    drawn = Image.open(BytesIO(base64.b64decode(answer["annotated_image"])))
    assert drawn.format == "JPEG"


def test_detect_gives_boxes_in_original_pixels(client, fake_ai):
    fake_ai(("pothole", 0.9, 0.1))
    file = BytesIO()
    Image.new("RGB", (3200, 2400)).save(file, "JPEG")  # shrunk to 1600: half size
    answer = send_photo(client, file.getvalue()).json()

    assert answer["image_width"] == 3200
    assert answer["detections"][0]["box"] == [20, 40, 220, 240]  # so everything x 2


@pytest.mark.parametrize("found", [[], [("crack", 0.49, 0.1)]])
def test_detect_needs_verification(client, fake_ai, found):
    fake_ai(*found)
    assert send_photo(client, make_photo()).json()["needs_verification"] is True


# ---------- Upload limits ----------
def test_not_a_photo_is_415(client):
    response = send_photo(client, b"I am a text file with a .jpg name")
    assert response.status_code == 415
    assert set(response.json()) == {"detail"}


def test_too_big_is_413(client):
    too_big = b"x" * (photos.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    response = send_photo(client, too_big)
    assert response.status_code == 413
    assert set(response.json()) == {"detail"}


def test_missing_photo_is_422(client):
    response = client.post("/api/v1/detect")
    assert response.status_code == 422
    assert response.json() == {"detail": "image: Field required"}


# ---------- Create ----------
def test_create_report(create):
    report = create(
        description="Deep hole near the gate", near_sensitive=True, location_source="exif"
    )

    assert set(report) == {
        "tracking_id", "category", "latitude", "longitude", "severity_score", "priority",
        "status", "created_at", "confidence", "location_source", "description",
        "near_sensitive", "main_road", "hazard_reported", "needs_verification", "updated_at",
        "severity_breakdown", "image_url", "annotated_image_url", "history",
        "possible_duplicates",
    }
    assert re.fullmatch(r"CL-[A-Z2-9]{6}", report["tracking_id"])
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", report["created_at"])
    assert report["status"] == "submitted"
    assert report["category"] == "pothole"
    assert report["severity_score"] == 55  # 30 + 10 (size) + 15 (sensitive place)
    assert report["priority"] == "High"
    assert report["needs_verification"] is False
    assert report["main_road"] is False
    assert report["possible_duplicates"] == []
    assert len(report["history"]) == 1
    assert report["history"][0]["old_status"] is None
    assert report["history"][0]["new_status"] == "submitted"


def test_missing_location_is_422(client, fake_ai):
    fake_ai(("pothole", 0.9, 0.1))
    files = {"image": ("photo.jpg", make_photo(), "image/jpeg")}
    response = client.post("/api/v1/reports", files=files, data={"location_source": "map"})
    assert response.status_code == 422
    assert "latitude: Field required" in response.json()["detail"]


@pytest.mark.parametrize(
    "wrong",
    [
        {"latitude": 91}, {"longitude": -181}, {"latitude": "nan"}, {"latitude": ""},
        {"location_source": "guess"}, {"description": "x" * 501}, {"category_override": "tree"},
    ],
)
def test_wrong_input_is_422(create, wrong):
    assert set(create(expect=422, **wrong)) == {"detail"}


def test_most_confident_detection_wins(create, fake_ai):
    fake_ai(("garbage", 0.8, 0.05), ("pothole", 0.6, 0.20), ("crack", 0.3, 0.01))
    report = create(category_override="crack")  # ignored: the AI found something
    assert report["category"] == "garbage"
    assert report["confidence"] == 0.8
    assert report["severity_score"] == 30  # 20 + 5 (size) + 5 (three detections)


def test_low_confidence_needs_verification(create, fake_ai):
    fake_ai(("pothole", 0.49, 0.1))
    assert create()["needs_verification"] is True
    fake_ai(("pothole", 0.5, 0.1))
    assert create()["needs_verification"] is False


def test_category_chosen_by_hand(create, fake_ai):
    fake_ai()
    report = create(category_override="garbage")
    assert report["category"] == "garbage"
    assert report["confidence"] == 0
    assert report["needs_verification"] is True
    assert report["severity_score"] == 20  # no size points


def test_nothing_found_and_no_category_is_422(create, fake_ai):
    fake_ai()
    assert "choose a category" in create(expect=422)["detail"]
    assert "choose a category" in create(expect=422, category_override="")["detail"]


# ---------- Read ----------
def test_get_report(client, create):
    created = create()
    created.pop("possible_duplicates")  # only in the create answer
    response = client.get(f"/api/v1/reports/{created['tracking_id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_tracking_id_may_be_lowercase(client, create):
    tracking_id = create()["tracking_id"]
    assert client.get(f"/api/v1/reports/{tracking_id.lower()}").status_code == 200


def test_images(client, create):
    report = create()
    photo = client.get(report["image_url"])
    annotated = client.get(report["annotated_image_url"])
    for response in (photo, annotated):
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert Image.open(BytesIO(response.content)).size == (320, 240)
    assert photo.content != annotated.content


@pytest.mark.parametrize("path", ["CL-AAAAAA", "CL-AAAAAA/image"])
def test_unknown_report_is_404(client, path):
    response = client.get(f"/api/v1/reports/{path}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Report not found"}


def test_list_newest_first_with_filters(client, create, fake_ai):
    first = create()
    fake_ai(("crack", 0.9, 0.0))
    second = create(photo_seed=1)

    everything = client.get("/api/v1/reports").json()
    assert everything["total"] == 2
    assert [item["tracking_id"] for item in everything["items"]] == [
        second["tracking_id"], first["tracking_id"],
    ]
    assert set(everything["items"][0]) == {
        "tracking_id", "category", "latitude", "longitude",
        "severity_score", "priority", "status", "created_at",
    }

    def count(query):
        return client.get(f"/api/v1/reports?{query}").json()["total"]

    assert count("category=crack") == 1
    assert count("priority=Medium") == 1  # the pothole: 30 + 10 = 40
    assert count("status=resolved") == 0
    assert count("status=&category=&priority=") == 2  # empty = no filter

    limited = client.get("/api/v1/reports?limit=1").json()
    assert len(limited["items"]) == 1
    assert limited["total"] == 2  # total ignores the limit

    assert client.get("/api/v1/reports?category=tree").status_code == 422


def test_unexpected_error_hides_the_reason(monkeypatch):
    def crash(pixels):
        raise RuntimeError("secret database password")

    monkeypatch.setattr(routes_reports, "detect", crash)
    # Normally a crash in the app also stops the test, which helps us debug.
    # Here we want the 500 answer that a real visitor would get.
    visitor = TestClient(app, raise_server_exceptions=False)
    response = send_photo(visitor, make_photo())
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal error"}
