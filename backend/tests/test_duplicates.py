"""Tests for the duplicate maths (no database)."""

import pytest

from backend.duplicates import get_dup_score, get_image_similarity, haversine_m


def test_distance_to_itself_is_zero():
    assert haversine_m(30.9, 75.85, 30.9, 75.85) == 0


def test_one_degree_of_latitude():
    # The Earth's circumference / 360 is about 111.2 km.
    assert haversine_m(30, 75, 31, 75) == pytest.approx(111_195, abs=5)


def test_longitude_shrinks_away_from_the_equator():
    # At 60 degrees north, a degree of longitude is half as long.
    at_equator = haversine_m(0, 75, 0, 76)
    at_sixty = haversine_m(60, 75, 60, 76)
    assert at_sixty == pytest.approx(at_equator / 2, rel=0.001)


def test_known_distance():
    # Delhi (India Gate) to Mumbai (Gateway of India): about 1160 km.
    assert haversine_m(28.6129, 77.2295, 18.9220, 72.8347) == pytest.approx(1_163_000, rel=0.01)


@pytest.mark.parametrize(
    "hash1, hash2, similarity",
    [
        ("ffffffffffffffff", "ffffffffffffffff", 1.0),  # same photo
        ("ffffffffffffffff", "fffffffffffffff0", 0.875),  # 4 bits differ: 1 - 4/32
        ("ffffffffffffffff", "ffffffff00000000", 0.0),  # 32 bits differ
        ("ffffffffffffffff", "0000000000000000", 0.0),  # 64 differ, never below 0
    ],
)
def test_image_similarity(hash1, hash2, similarity):
    assert get_image_similarity(hash1, hash2) == similarity


@pytest.mark.parametrize(
    "distance_m, image_similarity, score",
    [
        (0, 1.0, 1.0),  # same place, same photo
        (0, 0.0, 0.6),  # same place, different photo: just enough
        (25, 1.0, 0.7),  # 0.6 x 0.5 + 0.4 x 1
        (50, 1.0, 0.4),  # same photo but 50 m away: not enough
        (80, 0.0, 0.0),  # far away, never below 0
    ],
)
def test_dup_score(distance_m, image_similarity, score):
    assert get_dup_score(distance_m, image_similarity) == score
