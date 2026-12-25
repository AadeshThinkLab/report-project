"""Finds reports that may describe the same problem.

Two clues are combined into one score:
    geo  how close are the two places?   1 = same spot, 0 = 50 m apart
    img  how similar are the two photos? 1 = same photo, 0 = nothing alike

    dup_score = 0.6 * geo + 0.4 * img

A score of 0.6 or more is saved as a "pending" pair. A person (the admin) then
decides. This code NEVER merges or deletes a report.
"""

from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

import imagehash
from sqlalchemy import func
from sqlmodel import Session, select

from backend.models import DuplicateCandidate, Report, without_photos
from backend.severity import calculate_severity

MAX_DISTANCE_M = 50
MAX_AGE_DAYS = 30
MIN_SCORE = 0.6
GEO_WEIGHT = 0.6
IMAGE_WEIGHT = 0.4

# The fingerprints have 64 bits. Two unrelated photos differ in about half of
# them, so 32 different bits already means "not similar at all".
UNRELATED_BITS = 32

EARTH_RADIUS_M = 6_371_000

# Reports with these statuses are closed, so a new report can't repeat them.
CLOSED_STATUSES = ["resolved", "rejected"]


# ---------- Pure functions (no database) ----------
def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in metres between two points on the Earth.

    The Earth is round, so we can't use the school formula for a flat map.
    Haversine is the standard formula for distance on a ball.
    """
    lat1, lon1, lat2, lon2 = radians(lat1), radians(lon1), radians(lat2), radians(lon2)
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))


def get_image_similarity(hash1: str, hash2: str) -> float:
    """Compare two photo fingerprints. 1.0 = same, 0.0 = not similar.

    Subtracting two hashes gives the Hamming distance: the number of bits
    that are different.
    """
    different_bits = imagehash.hex_to_hash(hash1) - imagehash.hex_to_hash(hash2)
    # max(0, ...) because more than 32 different bits would go below zero.
    return max(0.0, 1 - different_bits / UNRELATED_BITS)


def get_dup_score(distance_m: float, image_similarity: float) -> float:
    """Combine both clues into one number from 0 to 1."""
    geo = max(0.0, 1 - distance_m / MAX_DISTANCE_M)
    return round(GEO_WEIGHT * geo + IMAGE_WEIGHT * image_similarity, 3)


# ---------- Functions that use the database ----------
def find_duplicates(session: Session, new_report: Report) -> list[Report]:
    """Compare a new report with older ones and save the likely pairs.

    Returns the older reports it may repeat, best match first. The caller must
    commit.
    """
    # Let the database do the rough search. 0.001 degrees of latitude is about
    # 111 m, so this safely contains everything within 50 m.
    older_reports = session.exec(
        select(Report)
        .where(
            Report.id != new_report.id,
            Report.category == new_report.category,
            Report.status.not_in(CLOSED_STATUSES),
            Report.created_at >= new_report.created_at - timedelta(days=MAX_AGE_DAYS),
            Report.created_at <= new_report.created_at,
            Report.latitude.between(new_report.latitude - 0.001, new_report.latitude + 0.001),
        )
        .options(*without_photos())  # we only need their fingerprints
    ).all()

    # Then compare exactly, one by one.
    matches = []
    for old_report in older_reports:
        distance_m = haversine_m(
            new_report.latitude, new_report.longitude,
            old_report.latitude, old_report.longitude,
        )
        if distance_m > MAX_DISTANCE_M:
            continue

        image_similarity = get_image_similarity(new_report.photo_hash, old_report.photo_hash)
        dup_score = get_dup_score(distance_m, image_similarity)
        if dup_score < MIN_SCORE:
            continue

        session.add(
            DuplicateCandidate(
                report_id=new_report.id,
                candidate_id=old_report.id,
                distance_m=round(distance_m, 1),
                image_similarity=round(image_similarity, 3),
                dup_score=dup_score,
            )
        )
        matches.append((dup_score, old_report))

    matches.sort(key=lambda match: match[0], reverse=True)
    return [old_report for _, old_report in matches]


def count_confirmed(session: Session, original: Report) -> int:
    """How many confirmed duplicates does this original report have?"""
    return session.exec(
        select(func.count())
        .select_from(DuplicateCandidate)
        .where(
            DuplicateCandidate.candidate_id == original.id,
            DuplicateCandidate.decision == "confirmed",
        )
    ).one()


def recalculate_severity(session: Session, original: Report) -> None:
    """Work out the severity again after the admin decided about a duplicate.

    We start from zero instead of adding 3 to the old score. So clicking
    "confirm" twice, or changing your mind, can never give a wrong score.
    """
    score, priority, breakdown = calculate_severity(
        category=original.category,
        area_ratio=original.area_ratio,
        detection_count=original.detection_count,
        near_sensitive=original.near_sensitive,
        main_road=original.main_road,
        hazard_reported=original.hazard_reported,
        confirmed_duplicates=count_confirmed(session, original),
        category_is_manual=original.category_is_manual,
    )
    original.severity_score = score
    original.priority = priority
    original.severity_breakdown = breakdown
