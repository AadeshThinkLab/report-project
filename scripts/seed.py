"""Fills the database with about 60 made-up reports, so the map and the
dashboard have something to show.

    python scripts/seed.py --lat 30.901 --lon 75.857
    python scripts/seed.py --clear          remove all demo reports again

Everything here is INVENTED: the photos are drawings and the confidence
numbers are random. Every row has is_demo = True and its description starts
with "[Demo]". Never present these as results of the AI.
"""

import argparse
import random
import sys
from datetime import timedelta
from pathlib import Path

import cv2
import imagehash
import numpy as np
from PIL import Image
from sqlmodel import Session, delete, or_, select

# Python looks for imports next to this file (scripts/). The backend folder is
# one level up, so we add that place to the search list.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db import create_tables, engine
from backend.detector_onnx import draw_boxes
from backend.duplicates import find_duplicates
from backend.models import DuplicateCandidate, Report, StatusHistory, utc_now
from backend.photos import to_jpeg
from backend.severity import calculate_severity
from backend.tracking import new_tracking_id

WIDTH, HEIGHT = 640, 480

DESCRIPTIONS = {
    "pothole": ["Deep hole in the lane", "Bikes swerve around it", "Fills with water when it rains"],
    "crack": ["Long crack along the road", "The crack is getting wider", "Broken surface near the edge"],
    "garbage": ["Pile of bags on the footpath", "Not collected for days", "Bad smell near the shops"],
}

# The usual life of a report. A demo report stops somewhere along the way.
STATUS_PATHS = [
    ["submitted"],
    ["submitted", "verified"],
    ["submitted", "verified", "in_progress"],
    ["submitted", "verified", "in_progress", "resolved"],
    ["submitted", "rejected"],
]
PATH_WEIGHTS = [35, 20, 15, 22, 8]  # how often each path is chosen


def draw_photo(category: str, rng: random.Random) -> tuple[np.ndarray, list[float]]:
    """Draw a simple fake street photo. Returns the picture and the box."""
    shade = rng.randint(110, 150)
    picture = np.full((HEIGHT, WIDTH, 3), shade, dtype=np.uint8)
    cv2.rectangle(picture, (0, 0), (WIDTH, rng.randint(40, 140)), (200, 170, 130), -1)  # sky

    # Half the width and half the height of the problem, and its centre.
    half_w, half_h = rng.randint(50, 210), rng.randint(35, 110)
    x = rng.randint(half_w, WIDTH - half_w)
    y = rng.randint(HEIGHT - 260 + half_h // 2, HEIGHT - half_h)

    if category == "pothole":
        cv2.ellipse(picture, (x, y), (half_w, half_h), 0, 0, 360, (50, 50, 55), -1)
    elif category == "crack":
        points = [
            (x - half_w + step * half_w // 4, y + rng.randint(-half_h, half_h)) for step in range(9)
        ]
        cv2.polylines(picture, [np.array(points)], False, (40, 40, 40), 6)
    else:
        for _ in range(14):
            corner_x = rng.randint(x - half_w, x + half_w - 30)
            corner_y = rng.randint(y - half_h, y + half_h - 30)
            colour = [rng.randint(30, 230) for _ in range(3)]
            cv2.rectangle(picture, (corner_x, corner_y), (corner_x + 30, corner_y + 30), colour, -1)

    cv2.putText(picture, "DEMO", (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
    return picture, [x - half_w, y - half_h, x + half_w, y + half_h]


def add_demo_reports(session: Session, lat: float, lon: float, count: int, seed: int) -> None:
    """Create the reports. The same seed gives the same demo data every time."""
    rng = random.Random(seed)

    # A few "problem streets" within about 3 km, so that hotspots appear.
    # 0.01 degrees is roughly 1 km.
    streets = [(lat + rng.gauss(0, 0.012), lon + rng.gauss(0, 0.012)) for _ in range(6)]

    # Oldest first, because a duplicate always points to an OLDER report.
    ages_in_hours = sorted((rng.uniform(1, 29 * 24) for _ in range(count)), reverse=True)
    earlier = []  # what we made so far, so that we can repeat some of it

    for age in ages_in_hours:
        created_at = utc_now() - timedelta(hours=age)

        if earlier and rng.random() < 0.15:
            # The same problem again: same picture, a few metres away.
            category, picture, box, old_lat, old_lon = rng.choice(earlier[-15:])
            latitude, longitude = old_lat + rng.gauss(0, 0.00005), old_lon + rng.gauss(0, 0.00005)
        else:
            category = rng.choices(["pothole", "garbage", "crack"], weights=[45, 30, 25])[0]
            picture, box = draw_photo(category, rng)
            if rng.random() < 0.5:
                street_lat, street_lon = rng.choice(streets)
                latitude, longitude = street_lat + rng.gauss(0, 0.0004), street_lon + rng.gauss(0, 0.0004)
            else:
                latitude, longitude = lat + rng.gauss(0, 0.015), lon + rng.gauss(0, 0.015)
            earlier.append((category, picture, box, latitude, longitude))

        confidence = round(rng.uniform(0.35, 0.95), 3)  # invented, see the top
        area_ratio = round((box[2] - box[0]) * (box[3] - box[1]) / (WIDTH * HEIGHT), 4)
        flags = {
            "near_sensitive": rng.random() < 0.35,
            "main_road": rng.random() < 0.5,
            "hazard_reported": rng.random() < 0.3,
        }
        detection_count = rng.choice([1, 1, 1, 2, 3])
        score, priority, breakdown = calculate_severity(
            category, area_ratio=area_ratio, detection_count=detection_count, **flags
        )
        path = rng.choices(STATUS_PATHS, weights=PATH_WEIGHTS)[0]
        # Spread the status changes over the time between creation and now.
        moments = [created_at + timedelta(hours=age * step / len(path)) for step in range(len(path))]

        rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
        annotated = draw_boxes(
            picture, [{"category": category, "confidence": confidence, "box": box}]
        )
        report = Report(
            tracking_id=new_tracking_id(session),
            category=category,
            confidence=confidence,
            needs_verification=confidence < 0.5,
            area_ratio=area_ratio,
            detection_count=detection_count,
            latitude=round(latitude, 6),
            longitude=round(longitude, 6),
            location_source=rng.choice(["exif", "map", "manual"]),
            description="[Demo] " + rng.choice(DESCRIPTIONS[category]),
            severity_score=score,
            priority=priority,
            severity_breakdown=breakdown,
            created_at=created_at,
            updated_at=moments[-1],
            photo_jpeg=to_jpeg(picture),
            annotated_jpeg=to_jpeg(annotated),
            photo_hash=str(imagehash.phash(Image.fromarray(rgb))),
            is_demo=True,
            **flags,
        )
        session.add(report)
        session.flush()  # gives the report its id
        find_duplicates(session, report)

        for old, new, moment in zip([None] + path, path, moments):
            session.add(
                StatusHistory(report_id=report.id, old_status=old, new_status=new, changed_at=moment)
            )
        report.status = path[-1]

    session.commit()


def clear_demo_reports(session: Session) -> int:
    """Delete the demo reports (is_demo = True) and nothing else."""
    demo_ids = session.exec(select(Report.id).where(Report.is_demo)).all()
    # First the rows that point to a report, then the reports themselves.
    # Otherwise Postgres refuses, because the pointers would lead nowhere.
    session.exec(
        delete(DuplicateCandidate).where(
            or_(
                DuplicateCandidate.report_id.in_(demo_ids),
                DuplicateCandidate.candidate_id.in_(demo_ids),
            )
        )
    )
    session.exec(delete(StatusHistory).where(StatusHistory.report_id.in_(demo_ids)))
    session.exec(delete(Report).where(Report.is_demo))
    session.commit()
    return len(demo_ids)


def main() -> None:
    parser = argparse.ArgumentParser(description="Add made-up demo reports to the database.")
    parser.add_argument("--lat", type=float, help="latitude of your city centre")
    parser.add_argument("--lon", type=float, help="longitude of your city centre")
    parser.add_argument("--count", type=int, default=60, help="how many reports (default 60)")
    parser.add_argument("--seed", type=int, default=1, help="another number = other demo data")
    parser.add_argument("--clear", action="store_true", help="delete the demo reports instead")
    args = parser.parse_args()
    if not args.clear and (args.lat is None or args.lon is None):
        parser.error("please give --lat and --lon (or use --clear)")

    # engine.url hides the password when it is printed.
    print(f"Database: {engine.url}")
    create_tables()
    with Session(engine) as session:
        if args.clear:
            print(f"Deleted {clear_demo_reports(session)} demo reports.")
        else:
            add_demo_reports(session, args.lat, args.lon, args.count, args.seed)
            print(f"Added {args.count} demo reports around {args.lat}, {args.lon}.")


if __name__ == "__main__":
    main()
