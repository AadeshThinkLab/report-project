"""The admin routes. Each one needs the header X-Admin-Token."""

import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlmodel import Session, select

from backend import config
from backend.db import get_session
from backend.duplicates import recalculate_severity
from backend.models import (
    DuplicateCandidate,
    Report,
    StatusHistory,
    utc_now,
    without_photos,
)
from backend.routes_reports import find_report, to_report_out
from backend.schemas import (
    Decision,
    DecisionUpdate,
    DuplicateOut,
    ReportOut,
    ReportSummary,
    StatusUpdate,
)

logger = logging.getLogger("civiclens.admin")


def require_admin(x_admin_token: Annotated[str, Header()] = "") -> None:
    """Let the request through only if it has the right password.

    compare_digest always takes the same time. A normal == stops at the first
    wrong letter, and that tiny time difference could help someone guess.
    """
    # An empty ADMIN_TOKEN means "not set up": then nobody gets in.
    is_right = config.ADMIN_TOKEN and secrets.compare_digest(
        x_admin_token.encode(), config.ADMIN_TOKEN.encode()
    )
    if not is_right:
        raise HTTPException(401, "Wrong or missing admin token")


# dependencies=[...] runs require_admin before EVERY route in this file, so we
# can't forget it on one of them.
router = APIRouter(prefix="/api/v1", tags=["admin"], dependencies=[Depends(require_admin)])


@router.patch("/reports/{tracking_id}/status", response_model=ReportOut)
def change_status(
    tracking_id: str, update: StatusUpdate, session: Session = Depends(get_session)
):
    """Change the status and remember the change. Any status may follow any other."""
    report = find_report(session, tracking_id)
    session.add(
        StatusHistory(
            report_id=report.id,
            old_status=report.status,
            new_status=update.status,
            note=update.note,
        )
    )
    report.status = update.status
    report.updated_at = utc_now()
    session.commit()
    logger.info("Report %s is now %s", report.tracking_id, report.status)
    return to_report_out(session, report)


def to_duplicate_outs(session: Session, pairs: list[DuplicateCandidate]) -> list[DuplicateOut]:
    """Add the two reports to each pair."""
    # Get all the reports with one query, instead of two queries for each pair.
    ids = {pair.report_id for pair in pairs} | {pair.candidate_id for pair in pairs}
    reports = session.exec(
        select(Report).where(Report.id.in_(ids)).options(*without_photos())
    ).all()
    summaries = {report.id: ReportSummary.model_validate(report) for report in reports}

    return [
        DuplicateOut(
            id=pair.id,
            report=summaries[pair.report_id],
            candidate=summaries[pair.candidate_id],
            distance_m=pair.distance_m,
            image_similarity=pair.image_similarity,
            dup_score=pair.dup_score,
            decision=pair.decision,
            created_at=pair.created_at,
        )
        for pair in pairs
    ]


@router.get("/duplicates", response_model=list[DuplicateOut])
def list_duplicates(decision: Decision = "pending", session: Session = Depends(get_session)):
    """Pairs of reports that may be the same problem, best match first."""
    pairs = session.exec(
        select(DuplicateCandidate)
        .where(DuplicateCandidate.decision == decision)
        .order_by(DuplicateCandidate.dup_score.desc(), DuplicateCandidate.id.desc())
    ).all()
    return to_duplicate_outs(session, pairs)


@router.post("/duplicates/{pair_id}/decision", response_model=DuplicateOut)
def decide_duplicate(
    pair_id: int, update: DecisionUpdate, session: Session = Depends(get_session)
):
    """The admin says whether two reports are the same problem.

    Both reports stay in the database. Only the severity of the original (the
    older report) changes: +3 for each confirmed duplicate, at most +9.
    """
    pair = session.get(DuplicateCandidate, pair_id)
    if pair is None:
        raise HTTPException(404, "Duplicate pair not found")

    pair.decision = update.decision
    original = session.exec(
        select(Report).where(Report.id == pair.candidate_id).options(*without_photos())
    ).one()
    recalculate_severity(session, original)
    original.updated_at = utc_now()
    session.commit()
    logger.info("Duplicate pair %s: %s", pair.id, pair.decision)
    return to_duplicate_outs(session, [pair])[0]
