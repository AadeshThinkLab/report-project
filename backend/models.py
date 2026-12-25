"""The three database tables. One class = one table, one attribute = one column.

    report               one row per citizen report (photos included)
    status_history       one row per status change of a report
    duplicate_candidate  one row per pair of reports that may be the same problem

These classes describe how data is STORED. schemas.py describes how data is
SENT to the frontend. They are separate because we don't want to send
everything we store (for example the photo bytes).
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, Column, LargeBinary
from sqlalchemy.orm import defer
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """The current time in UTC (the world's standard time).

    Every date in this project is UTC. The browser changes it to local time
    when it shows a date.
    """
    return datetime.now(timezone.utc)


class Report(SQLModel, table=True):
    __tablename__ = "report"

    # The internal number. Used to link tables; never shown to citizens.
    id: int | None = Field(default=None, primary_key=True)
    # The public code, for example CL-7F3K9Q.
    tracking_id: str = Field(unique=True, index=True)

    # What the problem is, and how sure the AI was (0.0 = chosen by hand).
    category: str = Field(index=True)
    category_is_manual: bool = False
    confidence: float = 0.0
    needs_verification: bool = False
    # Kept so that the severity can be calculated again later.
    area_ratio: float = 0.0
    detection_count: int = 0

    # Where it is.
    latitude: float
    longitude: float
    location_source: str

    # What the citizen told us.
    description: str | None = None
    near_sensitive: bool = False
    main_road: bool = False
    hazard_reported: bool = False

    # How serious it is.
    severity_score: int
    priority: str = Field(index=True)
    # A list of {factor, points, reason}, stored as JSON text.
    severity_breakdown: list = Field(sa_column=Column(JSON, nullable=False))

    status: str = Field(default="submitted", index=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)

    # The photos live in the database because Render wipes its disk on every
    # restart. LargeBinary = raw bytes (BLOB in SQLite, BYTEA in Postgres).
    photo_jpeg: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    annotated_jpeg: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    # A 64-bit "fingerprint" of the photo, used to find duplicates.
    photo_hash: str

    # True for the fake reports made by scripts/seed.py.
    is_demo: bool = False


def without_photos():
    """Add this to a query to leave the photo columns out:

        select(Report).options(*without_photos())

    A list of 200 reports would otherwise load 400 photos for nothing.
    """
    return defer(Report.photo_jpeg), defer(Report.annotated_jpeg)


class StatusHistory(SQLModel, table=True):
    __tablename__ = "status_history"

    id: int | None = Field(default=None, primary_key=True)
    # foreign_key: this number must be the id of a row in the report table.
    report_id: int = Field(foreign_key="report.id", index=True)
    old_status: str | None = None  # None for the first row: it had no status yet
    new_status: str
    note: str | None = None
    changed_at: datetime = Field(default_factory=utc_now)


class DuplicateCandidate(SQLModel, table=True):
    __tablename__ = "duplicate_candidate"

    id: int | None = Field(default=None, primary_key=True)
    # report = the NEW report. candidate = the OLDER one it may repeat
    # (the "original").
    report_id: int = Field(foreign_key="report.id", index=True)
    candidate_id: int = Field(foreign_key="report.id", index=True)
    distance_m: float
    image_similarity: float
    dup_score: float
    decision: str = Field(default="pending", index=True)
    created_at: datetime = Field(default_factory=utc_now)
