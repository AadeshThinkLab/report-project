"""Tests for the admin routes: password, status changes and duplicates."""

from datetime import timedelta

import pytest
from sqlmodel import select

from backend import config
from backend.models import DuplicateCandidate, Report, utc_now
from backend.tests.conftest import ADMIN

# 0.0001 degrees of latitude is about 11 metres.
METRES_11 = 0.0001


# ---------- Password ----------
@pytest.mark.parametrize("headers", [{}, {"X-Admin-Token": ""}, {"X-Admin-Token": "wrong"}])
@pytest.mark.parametrize(
    "method, path",
    [
        ("PATCH", "/api/v1/reports/CL-AAAAAA/status"),
        ("GET", "/api/v1/duplicates"),
        ("POST", "/api/v1/duplicates/1/decision"),
    ],
)
def test_admin_routes_need_the_token(client, method, path, headers):
    response = client.request(method, path, headers=headers)
    assert response.status_code == 401
    assert response.json() == {"detail": "Wrong or missing admin token"}


def test_empty_admin_token_locks_everyone_out(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_TOKEN", "")
    response = client.get("/api/v1/duplicates", headers={"X-Admin-Token": ""})
    assert response.status_code == 401


# ---------- Status ----------
def change_status(client, tracking_id, **body):
    return client.patch(f"/api/v1/reports/{tracking_id}/status", json=body, headers=ADMIN)


def test_status_history(client, create):
    tracking_id = create()["tracking_id"]
    assert change_status(client, tracking_id, status="verified").status_code == 200
    # Any status may follow any other, also backwards or the same one again.
    change_status(client, tracking_id, status="resolved", note="Filled with asphalt")
    change_status(client, tracking_id, status="submitted")
    report = change_status(client, tracking_id, status="submitted").json()

    assert report["status"] == "submitted"
    steps = [(row["old_status"], row["new_status"], row["note"]) for row in report["history"]]
    assert steps == [
        (None, "submitted", "Report created"),
        ("submitted", "verified", None),
        ("verified", "resolved", "Filled with asphalt"),
        ("resolved", "submitted", None),
        ("submitted", "submitted", None),
    ]


def test_status_errors(client, create):
    tracking_id = create()["tracking_id"]
    assert change_status(client, tracking_id, status="done").status_code == 422
    assert change_status(client, tracking_id).status_code == 422
    assert change_status(client, "CL-AAAAAA", status="verified").status_code == 404


# ---------- Finding duplicates ----------
def test_same_place_and_photo_is_a_possible_duplicate(client, create):
    old = create()
    new = create(latitude=30.9 + METRES_11)
    assert new["possible_duplicates"] == [old["tracking_id"]]

    pairs = client.get("/api/v1/duplicates?decision=pending", headers=ADMIN).json()
    assert len(pairs) == 1
    pair = pairs[0]
    assert set(pair) == {
        "id", "report", "candidate", "distance_m", "image_similarity", "dup_score",
        "decision", "created_at",
    }
    assert pair["report"]["tracking_id"] == new["tracking_id"]
    assert pair["candidate"]["tracking_id"] == old["tracking_id"]
    assert pair["distance_m"] == pytest.approx(11.1, abs=0.1)
    assert pair["image_similarity"] == 1
    # 0.6 x (1 - 11.1/50) + 0.4 x 1 = 0.867
    assert pair["dup_score"] == pytest.approx(0.867, abs=0.001)
    assert pair["decision"] == "pending"


def test_not_a_duplicate_if_far_away(create):
    create()
    assert create(latitude=30.9 + 5 * METRES_11)["possible_duplicates"] == []  # 55 m


def test_not_a_duplicate_if_other_category(create, fake_ai):
    create()
    fake_ai(("crack", 0.9, 0.1))
    assert create()["possible_duplicates"] == []


@pytest.mark.parametrize("closed", ["resolved", "rejected"])
def test_not_a_duplicate_of_a_closed_report(client, create, closed):
    change_status(client, create()["tracking_id"], status=closed)
    assert create()["possible_duplicates"] == []


def test_not_a_duplicate_of_an_old_report(create, session):
    create()
    old_report = session.exec(select(Report)).one()
    old_report.created_at = utc_now() - timedelta(days=31)
    session.commit()
    assert create()["possible_duplicates"] == []


# ---------- Deciding about duplicates ----------
def decide(client, pair_id, decision):
    return client.post(
        f"/api/v1/duplicates/{pair_id}/decision", json={"decision": decision}, headers=ADMIN
    )


def test_confirming_adds_three_points_and_deletes_nothing(client, create):
    original = create()
    copy = create()
    url = f"/api/v1/reports/{original['tracking_id']}"
    assert original["severity_score"] == 40

    response = decide(client, 1, "confirmed")
    assert response.status_code == 200
    assert response.json()["decision"] == "confirmed"
    assert response.json()["candidate"]["severity_score"] == 43

    decide(client, 1, "confirmed")  # a second click changes nothing
    report = client.get(url).json()
    assert report["severity_score"] == 43
    assert report["severity_breakdown"][-1]["factor"] == "confirmed_duplicates"

    decide(client, 1, "rejected")  # changing your mind takes the points away
    assert client.get(url).json()["severity_score"] == 40

    # Both reports still exist, and the copy kept its own score.
    assert client.get("/api/v1/reports").json()["total"] == 2
    copy_url = f"/api/v1/reports/{copy['tracking_id']}"
    assert client.get(copy_url).json()["severity_score"] == 40


def test_duplicate_points_stop_at_nine(client, create, session):
    original = create()
    for _ in range(4):
        create()
    pairs = session.exec(select(DuplicateCandidate).where(DuplicateCandidate.candidate_id == 1)).all()
    assert len(pairs) == 4
    for pair in pairs:
        decide(client, pair.id, "confirmed")
    report = client.get(f"/api/v1/reports/{original['tracking_id']}").json()
    assert report["severity_score"] == 49  # 40 + 9, not 40 + 12


def test_decision_errors(client, create):
    create()
    create()
    assert decide(client, 1, "pending").status_code == 422
    assert decide(client, 999, "confirmed").status_code == 404


def test_decided_pairs_leave_the_pending_list(client, create):
    create()
    create()
    decide(client, 1, "rejected")
    assert client.get("/api/v1/duplicates", headers=ADMIN).json() == []
    rejected = client.get("/api/v1/duplicates?decision=rejected", headers=ADMIN).json()
    assert len(rejected) == 1
