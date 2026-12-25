"""Tracking IDs like CL-7F3K9Q, the code a citizen uses to follow a report."""

import secrets

from sqlmodel import Session, select

from backend.models import Report

# No I, O, 0 or 1: they look alike when someone copies the code by hand.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6


def make_tracking_id() -> str:
    """Make one random ID.

    `secrets` is Python's random generator for things people should not be
    able to guess. 32 letters, 6 times = about 1 billion possible codes.
    """
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    return f"CL-{code}"


def new_tracking_id(session: Session) -> str:
    """Make an ID that no report uses yet."""
    while True:
        tracking_id = make_tracking_id()
        already_used = session.exec(
            select(Report.id).where(Report.tracking_id == tracking_id)
        ).first()
        if already_used is None:
            return tracking_id
