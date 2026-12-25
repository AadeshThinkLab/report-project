"""Numbers for the analytics page."""

from collections import Counter
from datetime import timedelta
from typing import get_args

from fastapi import APIRouter, Depends
from sqlalchemy import Numeric, cast, func
from sqlmodel import Session, select

from backend.db import get_session
from backend.models import Report, utc_now
from backend.schemas import Category, DayCount, Hotspot, Priority, StatsSummary, Status

router = APIRouter(prefix="/api/v1/stats", tags=["stats"])

DAYS = 30


def count_by(session: Session, column, allowed_words) -> dict[str, int]:
    """Count the reports for each value of a column.

    SQL: SELECT status, COUNT(*) FROM report GROUP BY status
    """
    rows = session.exec(select(column, func.count()).group_by(column)).all()
    counts = dict(rows)
    # SQL only returns values that exist. We add the missing ones as 0, so a
    # chart always has all its bars.
    return {word: counts.get(word, 0) for word in get_args(allowed_words)}


@router.get("/summary", response_model=StatsSummary)
def get_summary(session: Session = Depends(get_session)):
    """Totals, and the number of new reports on each of the last 30 days."""
    today = utc_now().date()
    first_day = today - timedelta(days=DAYS - 1)  # today is one of the 30 days

    # A little earlier than needed; the dates below pick exactly the 30 days.
    moments = session.exec(
        select(Report.created_at).where(Report.created_at >= utc_now() - timedelta(days=DAYS))
    ).all()
    per_day = Counter(moment.date() for moment in moments)

    days = [first_day + timedelta(days=number) for number in range(DAYS)]
    return StatsSummary(
        total=session.exec(select(func.count()).select_from(Report)).one(),
        by_status=count_by(session, Report.status, Status),
        by_category=count_by(session, Report.category, Category),
        by_priority=count_by(session, Report.priority, Priority),
        per_day=[DayCount(date=str(day), count=per_day[day]) for day in days],
    )


@router.get("/hotspots", response_model=list[Hotspot])
def get_hotspots(session: Session = Depends(get_session)):
    """The 10 places with the most reports.

    Rounding to 3 decimals puts reports within about 100 m in the same group.
    """
    # Postgres can only round to 3 decimals if the number is a NUMERIC.
    latitude = func.round(cast(Report.latitude, Numeric), 3).label("rounded_latitude")
    longitude = func.round(cast(Report.longitude, Numeric), 3).label("rounded_longitude")
    count = func.count()
    avg_severity = func.avg(Report.severity_score)

    rows = session.exec(
        select(latitude, longitude, count, avg_severity)
        .group_by("rounded_latitude", "rounded_longitude")
        .order_by(count.desc(), avg_severity.desc())
        .limit(10)
    ).all()
    return [
        Hotspot(latitude=lat, longitude=lon, count=number, avg_severity=round(float(average), 1))
        for lat, lon, number, average in rows
    ]
