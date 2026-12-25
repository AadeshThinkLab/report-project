"""The API contract: the exact shape of everything we receive and send.

FastAPI uses these classes to check incoming data (wrong data -> error 422),
to turn our answers into JSON, and to write the /docs page.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    computed_field,
)

# ---------- Allowed words ----------
# Literal means "exactly one of these words". Anything else gives a 422.
Category = Literal["pothole", "crack", "garbage"]
Status = Literal["submitted", "verified", "in_progress", "resolved", "rejected"]
Priority = Literal["Low", "Medium", "High", "Critical"]
LocationSource = Literal["exif", "map", "manual"]
Decision = Literal["pending", "confirmed", "rejected"]


def empty_to_none(value):
    """A dropdown set to "All" sends ?status= (empty). That means no filter."""
    return value or None


# The same words, but for filters in the address: empty or missing is fine.
StatusFilter = Annotated[Status | None, BeforeValidator(empty_to_none)]
CategoryFilter = Annotated[Category | None, BeforeValidator(empty_to_none)]
PriorityFilter = Annotated[Priority | None, BeforeValidator(empty_to_none)]


def to_iso_z(moment: datetime) -> str:
    """2026-12-25 10:30:00 -> "2026-12-25T10:30:00Z" (Z means UTC)."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


# A datetime that is always sent in the format above.
UtcDateTime = Annotated[datetime, PlainSerializer(to_iso_z, return_type=str)]


# ---------- Detection ----------
class Detection(BaseModel):
    """One thing the AI found in a photo."""

    category: Category
    confidence: float  # 0-1, 3 decimals
    box: list[float]  # [x1, y1, x2, y2] = left, top, right, bottom, in pixels
    area_ratio: float  # area of the box / area of the photo, 0-1


class Gps(BaseModel):
    latitude: float
    longitude: float


class DetectResult(BaseModel):
    """Answer of POST /api/v1/detect."""

    detections: list[Detection]  # most confident first
    annotated_image: str  # the photo with boxes drawn on it, base64 JPEG
    image_width: int
    image_height: int
    gps: Gps | None
    needs_verification: bool


# ---------- Reports ----------
class SeverityFactor(BaseModel):
    """One line of the severity explanation."""

    factor: str
    points: int
    reason: str


class HistoryItem(BaseModel):
    # from_attributes lets us build this straight from a database row:
    # HistoryItem.model_validate(row)
    model_config = ConfigDict(from_attributes=True)

    old_status: Status | None
    new_status: Status
    note: str | None
    changed_at: UtcDateTime


class ReportSummary(BaseModel):
    """The short version, for lists and map markers."""

    model_config = ConfigDict(from_attributes=True)

    tracking_id: str
    category: Category
    latitude: float
    longitude: float
    severity_score: int
    priority: Priority
    status: Status
    created_at: UtcDateTime


class ReportList(BaseModel):
    items: list[ReportSummary]
    total: int  # how many reports match, even if `limit` cut the list


class ReportOut(ReportSummary):
    """The full version. It has everything in ReportSummary plus these."""

    confidence: float  # 0.0 when the category was chosen by hand
    location_source: LocationSource
    description: str | None
    near_sensitive: bool
    main_road: bool
    hazard_reported: bool
    needs_verification: bool
    updated_at: UtcDateTime
    severity_breakdown: list[SeverityFactor]
    history: list[HistoryItem] = []

    # computed_field: not stored anywhere, worked out from tracking_id.
    @computed_field
    @property
    def image_url(self) -> str:
        return f"/api/v1/reports/{self.tracking_id}/image"

    @computed_field
    @property
    def annotated_image_url(self) -> str:
        return f"/api/v1/reports/{self.tracking_id}/image?annotated=true"


class ReportCreated(ReportOut):
    """Answer of POST /api/v1/reports: a ReportOut plus possible duplicates."""

    possible_duplicates: list[str] = []  # tracking IDs


# ---------- Admin ----------
class StatusUpdate(BaseModel):
    """Body of PATCH /api/v1/reports/{tracking_id}/status."""

    status: Status
    note: str | None = Field(default=None, max_length=500)


class DecisionUpdate(BaseModel):
    """Body of POST /api/v1/duplicates/{id}/decision."""

    decision: Literal["confirmed", "rejected"]


class DuplicateOut(BaseModel):
    id: int
    report: ReportSummary  # the new report
    candidate: ReportSummary  # the older report it may repeat
    distance_m: float
    image_similarity: float
    dup_score: float
    decision: Decision
    created_at: UtcDateTime


# ---------- Statistics ----------
class DayCount(BaseModel):
    date: str  # "2026-12-25"
    count: int


class StatsSummary(BaseModel):
    total: int
    by_status: dict[str, int]
    by_category: dict[str, int]
    by_priority: dict[str, int]
    per_day: list[DayCount]


class Hotspot(BaseModel):
    latitude: float
    longitude: float
    count: int
    avg_severity: float
