"""Tests for the statistics."""

from datetime import timedelta

from sqlmodel import select

from backend.models import Report, utc_now
from backend.tests.conftest import ADMIN


def test_empty_database(client):
    stats = client.get("/api/v1/stats/summary").json()
    assert stats["total"] == 0
    assert stats["by_status"] == {
        "submitted": 0, "verified": 0, "in_progress": 0, "resolved": 0, "rejected": 0,
    }
    assert len(stats["per_day"]) == 30
    assert client.get("/api/v1/stats/hotspots").json() == []


def test_totals(client, create, fake_ai, session):
    create()
    second = create(photo_seed=1)
    fake_ai(("crack", 0.9, 0.0))
    create(photo_seed=2)
    client.patch(
        f"/api/v1/reports/{second['tracking_id']}/status",
        json={"status": "resolved"}, headers=ADMIN,
    )
    # Pretend the first report is 40 days old: too old for per_day.
    first = session.exec(select(Report).where(Report.id == 1)).one()
    first.created_at = utc_now() - timedelta(days=40)
    session.commit()

    stats = client.get("/api/v1/stats/summary").json()
    assert set(stats) == {"total", "by_status", "by_category", "by_priority", "per_day"}
    assert stats["total"] == 3
    assert stats["by_category"] == {"pothole": 2, "crack": 1, "garbage": 0}
    assert stats["by_priority"] == {"Low": 1, "Medium": 2, "High": 0, "Critical": 0}
    assert stats["by_status"]["submitted"] == 2
    assert stats["by_status"]["resolved"] == 1

    assert stats["per_day"][-1] == {"date": str(utc_now().date()), "count": 2}
    assert sum(day["count"] for day in stats["per_day"]) == 2


def test_hotspots(client, create):
    # The first two round to 30.900, 75.850. The third is somewhere else.
    create(latitude=30.9001, longitude=75.8502)
    create(latitude=30.8998, longitude=75.8499, main_road=True)
    create(latitude=30.95, longitude=75.80)

    hotspots = client.get("/api/v1/stats/hotspots").json()
    assert hotspots == [
        {"latitude": 30.9, "longitude": 75.85, "count": 2, "avg_severity": 45.0},  # 40 and 50
        {"latitude": 30.95, "longitude": 75.8, "count": 1, "avg_severity": 40.0},
    ]


def test_at_most_ten_hotspots(client, create):
    for number in range(12):
        create(latitude=30 + number / 10)
    assert len(client.get("/api/v1/stats/hotspots").json()) == 10
