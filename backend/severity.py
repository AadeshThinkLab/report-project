"""The severity score: how serious is a report, from 0 to 100?

This is a "pure function": the same input always gives the same output, and it
touches no database and no files. That makes it easy to test and to explain.

The score is made of simple rules, not AI, so we can always say WHY a report
got its score. That list of reasons is called the breakdown.
"""

# Points for the kind of problem.
BASE_POINTS = {"pothole": 30, "garbage": 20, "crack": 15}

# A box that covers 25% of the photo (or more) gets all 25 size points.
FULL_SIZE_RATIO = 0.25
MAX_SIZE_POINTS = 25

MANY_DETECTIONS = 3
MANY_DETECTIONS_POINTS = 5

NEAR_SENSITIVE_POINTS = 15
MAIN_ROAD_POINTS = 10
HAZARD_POINTS = 10

DUPLICATE_POINTS = 3  # for each confirmed duplicate...
MAX_DUPLICATE_POINTS = 9  # ...but never more than this

MAX_SCORE = 100


def get_priority(score: int) -> str:
    """Turn a score into a word."""
    if score >= 70:
        return "Critical"
    if score >= 50:
        return "High"
    if score >= 30:
        return "Medium"
    return "Low"


def calculate_severity(
    category: str,
    area_ratio: float = 0.0,
    detection_count: int = 0,
    near_sensitive: bool = False,
    main_road: bool = False,
    hazard_reported: bool = False,
    confirmed_duplicates: int = 0,
    category_is_manual: bool = False,
) -> tuple[int, str, list[dict]]:
    """Return (score, priority, breakdown).

    The points in the breakdown always add up to the score.
    """
    breakdown = []

    def add(factor: str, points: int, reason: str) -> None:
        breakdown.append({"factor": factor, "points": points, "reason": reason})

    # 1. What is it?
    add("category", BASE_POINTS[category], f"Starting points for a {category}")

    # 2. How big is it? Without an AI box we can't know, so 0 points.
    if category_is_manual:
        add("size", 0, "The category was chosen by hand, so the size is unknown")
    else:
        share = min(area_ratio / FULL_SIZE_RATIO, 1)  # 0 to 1, never above 1
        points = int(share * MAX_SIZE_POINTS + 0.5)  # +0.5 = round to nearest
        add("size", points, f"The problem covers {area_ratio:.0%} of the photo")

    # 3. How many are there?
    if detection_count >= MANY_DETECTIONS:
        add("count", MANY_DETECTIONS_POINTS, f"{detection_count} problems in one photo")

    # 4. Where is it, and did it already cause harm?
    if near_sensitive:
        add("near_sensitive", NEAR_SENSITIVE_POINTS, "Near a school or hospital")
    if main_road:
        add("main_road", MAIN_ROAD_POINTS, "On a main road")
    if hazard_reported:
        add("hazard_reported", HAZARD_POINTS, "An accident or injury was reported")

    # 5. Did other people report the same problem?
    if confirmed_duplicates > 0:
        points = min(confirmed_duplicates * DUPLICATE_POINTS, MAX_DUPLICATE_POINTS)
        add("confirmed_duplicates", points, f"Confirmed duplicates: {confirmed_duplicates}")

    # 6. Never go above 100. We show the cut as its own line, so the
    #    breakdown still adds up.
    score = sum(item["points"] for item in breakdown)
    if score > MAX_SCORE:
        add("cap", MAX_SCORE - score, "The score stops at 100")
        score = MAX_SCORE

    return score, get_priority(score), breakdown
