"""Tests for tracking IDs."""

import re

from backend import tracking


def test_format():
    for _ in range(200):
        tracking_id = tracking.make_tracking_id()
        assert re.fullmatch(r"CL-[A-HJ-NP-Z2-9]{6}", tracking_id)


def test_no_confusing_letters():
    for letter in "IO01":
        assert letter not in tracking.ALPHABET
    assert len(tracking.ALPHABET) == 32


def test_ids_are_different():
    ids = {tracking.make_tracking_id() for _ in range(1000)}
    assert len(ids) == 1000
