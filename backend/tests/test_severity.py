"""Tests for the severity score. Try to work out each number by hand first."""

import pytest

from backend.severity import calculate_severity, get_priority


@pytest.mark.parametrize(
    "score, priority",
    [
        (0, "Low"), (29, "Low"),
        (30, "Medium"), (49, "Medium"),
        (50, "High"), (69, "High"),
        (70, "Critical"), (100, "Critical"),
    ],
)
def test_priority_boundaries(score, priority):
    assert get_priority(score) == priority


@pytest.mark.parametrize("category, points", [("pothole", 30), ("garbage", 20), ("crack", 15)])
def test_base_points(category, points):
    score, _, _ = calculate_severity(category)
    assert score == points


@pytest.mark.parametrize(
    "area_ratio, points",
    [
        (0.0, 0),
        (0.10, 10),   # 0.10 / 0.25 = 0.4, and 0.4 x 25 = 10
        (0.125, 13),  # 12.5 rounds up to 13
        (0.25, 25),   # exactly the full size
        (0.90, 25),   # bigger than that changes nothing
    ],
)
def test_size_points(area_ratio, points):
    score, _, _ = calculate_severity("crack", area_ratio=area_ratio)
    assert score == 15 + points


def test_manual_category_gets_no_size_points():
    score, _, breakdown = calculate_severity("pothole", area_ratio=0.5, category_is_manual=True)
    assert score == 30
    assert breakdown[1]["factor"] == "size"
    assert breakdown[1]["points"] == 0


@pytest.mark.parametrize("count, points", [(1, 0), (2, 0), (3, 5), (10, 5)])
def test_many_detections(count, points):
    score, _, _ = calculate_severity("crack", detection_count=count)
    assert score == 15 + points


def test_context_flags():
    assert calculate_severity("crack", near_sensitive=True)[0] == 30
    assert calculate_severity("crack", main_road=True)[0] == 25
    assert calculate_severity("crack", hazard_reported=True)[0] == 25


@pytest.mark.parametrize("duplicates, points", [(0, 0), (1, 3), (2, 6), (3, 9), (4, 9), (50, 9)])
def test_duplicates_stop_at_nine(duplicates, points):
    score, _, _ = calculate_severity("crack", confirmed_duplicates=duplicates)
    assert score == 15 + points


def test_score_stops_at_100():
    # 30 + 25 + 5 + 15 + 10 + 10 + 9 = 104, which must become 100
    score, priority, breakdown = calculate_severity(
        "pothole", area_ratio=1.0, detection_count=5, near_sensitive=True,
        main_road=True, hazard_reported=True, confirmed_duplicates=3,
    )
    assert score == 100
    assert priority == "Critical"
    assert breakdown[-1] == {"factor": "cap", "points": -4, "reason": "The score stops at 100"}


def test_breakdown_adds_up_to_the_score():
    score, _, breakdown = calculate_severity(
        "garbage", area_ratio=0.07, detection_count=3, main_road=True, confirmed_duplicates=2
    )
    assert score == sum(item["points"] for item in breakdown)
