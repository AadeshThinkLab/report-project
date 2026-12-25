"""The public routes: detect, create a report, list reports, show one report."""

import base64
import logging
import threading
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func
from sqlmodel import Session, select

from backend.db import get_session
from backend.detector_onnx import detect, draw_boxes
from backend.duplicates import find_duplicates
from backend.models import Report, StatusHistory, without_photos
from backend.photos import Photo, read_photo, to_jpeg
from backend.schemas import (
    Category,
    CategoryFilter,
    DetectResult,
    HistoryItem,
    LocationSource,
    PriorityFilter,
    ReportCreated,
    ReportList,
    ReportOut,
    ReportSummary,
    StatusFilter,
)
from backend.severity import calculate_severity
from backend.tracking import new_tracking_id

logger = logging.getLogger("civiclens.reports")

router = APIRouter(prefix="/api/v1", tags=["reports"])

# Below this confidence a person should check the AI's answer.
SURE_ENOUGH = 0.5

# A lock is like the key to a single toilet: whoever has it goes in, the
# others wait. Opening a photo and running the AI both need a lot of memory.
# Several at once could need more than Render's free 512 MB.
one_at_a_time = threading.Lock()


# ---------- Helpers ----------
def analyse(image: UploadFile) -> tuple[Photo, list[dict]]:
    """Open the photo and run the AI on it, one visitor after the other."""
    with one_at_a_time:
        photo = read_photo(image)
        return photo, detect(photo.pixels)


def is_unsure(detections: list[dict]) -> bool:
    """True if the AI found nothing, or its best guess is weak."""
    return not detections or detections[0]["confidence"] < SURE_ENOUGH


def find_report(session: Session, tracking_id: str) -> Report:
    """Get a report by its public code, or answer 404."""
    report = session.exec(
        select(Report)
        .where(Report.tracking_id == tracking_id.strip().upper())
        .options(*without_photos())
    ).first()
    if report is None:
        raise HTTPException(404, "Report not found")
    return report


def to_report_out(session: Session, report: Report, shape=ReportOut):
    """Database row -> what we send, including the status history.

    shape is ReportOut, or ReportCreated right after creating a report.
    """
    history = session.exec(
        select(StatusHistory)
        .where(StatusHistory.report_id == report.id)
        .order_by(StatusHistory.id)  # oldest first
    ).all()
    result = shape.model_validate(report)
    result.history = [HistoryItem.model_validate(row) for row in history]
    return result


# ---------- Routes ----------
# These are normal functions (def, not async def). FastAPI then runs each one
# in its own thread, so a slow AI call does not block the other visitors.


@router.post("/detect", response_model=DetectResult)
def detect_problems(image: UploadFile):
    """Look at a photo and say what is in it. Nothing is saved."""
    photo, detections = analyse(image)
    annotated = to_jpeg(draw_boxes(photo.pixels, detections))

    # The AI looked at the smaller copy, but the contract promises boxes in
    # the pixels of the original photo. So we scale them back up.
    scale = photo.original_width / photo.pixels.shape[1]
    for detection in detections:
        detection["box"] = [round(value * scale, 1) for value in detection["box"]]

    return DetectResult(
        detections=detections,
        # JSON can only hold text, so the picture is written as base64 letters.
        annotated_image=base64.b64encode(annotated).decode(),
        image_width=photo.original_width,
        image_height=photo.original_height,
        gps=photo.gps,
        needs_verification=is_unsure(detections),
    )


@router.post("/reports", response_model=ReportCreated, status_code=201)
def create_report(
    image: UploadFile,
    latitude: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
    longitude: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
    location_source: Annotated[LocationSource, Form()],
    description: Annotated[str | None, Form(max_length=500)] = None,
    near_sensitive: Annotated[bool, Form()] = False,
    main_road: Annotated[bool, Form()] = False,
    hazard_reported: Annotated[bool, Form()] = False,
    category_override: Annotated[Category | None, Form()] = None,
    session: Session = Depends(get_session),
):
    """Save a new report."""
    # 1. Run the AI again. We never trust a result sent by the browser,
    #    because anyone can change what their browser sends.
    photo, detections = analyse(image)

    # 2. Choose the category: the most confident detection wins. The
    #    citizen's own choice only counts if the AI found nothing.
    if detections:
        category = detections[0]["category"]
        confidence = detections[0]["confidence"]
        area_ratio = detections[0]["area_ratio"]
    elif category_override:
        category, confidence, area_ratio = category_override, 0.0, 0.0
    else:
        raise HTTPException(
            422, "The AI found no problem in this photo. Please choose a category."
        )

    # 3. How serious is it?
    score, priority, breakdown = calculate_severity(
        category=category,
        area_ratio=area_ratio,
        detection_count=len(detections),
        near_sensitive=near_sensitive,
        main_road=main_road,
        hazard_reported=hazard_reported,
        category_is_manual=not detections,
    )

    # 4. Save everything. flush() sends the report to the database so that it
    #    gets its id, but nothing is final until commit(). If something fails
    #    before that, the database forgets all of it.
    report = Report(
        tracking_id=new_tracking_id(session),
        category=category,
        category_is_manual=not detections,
        confidence=confidence,
        needs_verification=is_unsure(detections),
        area_ratio=area_ratio,
        detection_count=len(detections),
        latitude=latitude,
        longitude=longitude,
        location_source=location_source,
        description=description,
        near_sensitive=near_sensitive,
        main_road=main_road,
        hazard_reported=hazard_reported,
        severity_score=score,
        priority=priority,
        severity_breakdown=breakdown,
        photo_jpeg=to_jpeg(photo.pixels),
        annotated_jpeg=to_jpeg(draw_boxes(photo.pixels, detections)),
        photo_hash=photo.photo_hash,
    )
    session.add(report)
    session.flush()
    session.add(StatusHistory(report_id=report.id, new_status="submitted", note="Report created"))

    # 5. Did someone report this before? We only save the suspicion.
    similar_reports = find_duplicates(session, report)
    session.commit()
    logger.info("New report %s: %s, severity %s", report.tracking_id, category, score)

    answer = to_report_out(session, report, ReportCreated)
    answer.possible_duplicates = [similar.tracking_id for similar in similar_reports]
    return answer


@router.get("/reports", response_model=ReportList)
def list_reports(
    status: StatusFilter = None,
    category: CategoryFilter = None,
    priority: PriorityFilter = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    session: Session = Depends(get_session),
):
    """The newest reports, for the map and the admin table."""
    # Collect the conditions first, because we need them in two queries.
    conditions = []
    if status:
        conditions.append(Report.status == status)
    if category:
        conditions.append(Report.category == category)
    if priority:
        conditions.append(Report.priority == priority)

    total = session.exec(select(func.count()).select_from(Report).where(*conditions)).one()
    reports = session.exec(
        select(Report)
        .where(*conditions)
        .options(*without_photos())
        .order_by(Report.created_at.desc(), Report.id.desc())  # newest first
        .limit(limit)
    ).all()
    return ReportList(
        items=[ReportSummary.model_validate(report) for report in reports],
        total=total,
    )


@router.get("/reports/{tracking_id}", response_model=ReportOut)
def get_report(tracking_id: str, session: Session = Depends(get_session)):
    """Everything about one report."""
    return to_report_out(session, find_report(session, tracking_id))


@router.get("/reports/{tracking_id}/image", response_class=Response)
def get_image(tracking_id: str, annotated: bool = False, session: Session = Depends(get_session)):
    """The photo itself. Use this address directly in <img src="...">."""
    report = find_report(session, tracking_id)
    # The photos were left out of the query. Reading the attribute now makes
    # SQLAlchemy fetch only this one.
    jpeg = report.annotated_jpeg if annotated else report.photo_jpeg
    # A stored photo never changes, so the browser may keep it for a day.
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
