"""Tests for the demo data script."""

from sqlmodel import func, select

from backend.models import DuplicateCandidate, Report, StatusHistory
from scripts.seed import add_demo_reports, clear_demo_reports


def count(session, table):
    return session.exec(select(func.count()).select_from(table)).one()


def test_seed_and_clear(session, client, create):
    real = create()  # one real report that must survive

    add_demo_reports(session, lat=30.9, lon=75.85, count=60, seed=1)
    demo = session.exec(select(Report).where(Report.is_demo)).all()
    assert len(demo) == 60
    assert all(report.description.startswith("[Demo]") for report in demo)
    # A useful demo shows every category and every priority.
    assert {report.category for report in demo} == {"pothole", "crack", "garbage"}
    assert {report.priority for report in demo} == {"Low", "Medium", "High", "Critical"}
    assert count(session, DuplicateCandidate) > 0

    # The routes can show them.
    assert client.get("/api/v1/reports").json()["total"] == 61
    assert client.get(f"/api/v1/reports/{demo[0].tracking_id}").status_code == 200

    assert clear_demo_reports(session) == 60
    left = client.get("/api/v1/reports").json()["items"]
    assert [item["tracking_id"] for item in left] == [real["tracking_id"]]
    assert count(session, StatusHistory) == 1
