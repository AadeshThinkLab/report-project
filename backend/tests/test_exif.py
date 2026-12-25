"""Tests for reading the GPS position from a photo."""

from io import BytesIO

import pytest
from PIL import Image

from backend.exif import GPS_INFO, read_gps, to_decimal


def photo_with_gps(gps: dict | None) -> Image.Image:
    """Make a small JPEG in memory, with this GPS data in its EXIF."""
    exif = Image.Exif()
    if gps is not None:
        exif[GPS_INFO] = gps
    file = BytesIO()
    Image.new("RGB", (20, 20)).save(file, "JPEG", exif=exif)
    return Image.open(file)


def test_to_decimal():
    assert to_decimal((30, 54, 3.6), "N") == pytest.approx(30.901)
    assert to_decimal((30, 54, 3.6), "S") == pytest.approx(-30.901)


def test_reads_position():
    image = photo_with_gps({1: "N", 2: (30.0, 54.0, 3.6), 3: "E", 4: (75.0, 51.0, 0.0)})
    assert read_gps(image) == {"latitude": 30.901, "longitude": 75.85}


def test_south_and_west_are_negative():
    image = photo_with_gps({1: "S", 2: (33.0, 30.0, 0.0), 3: "W", 4: (70.0, 30.0, 0.0)})
    assert read_gps(image) == {"latitude": -33.5, "longitude": -70.5}


@pytest.mark.parametrize(
    "gps",
    [
        None,  # no EXIF at all
        {1: "N", 2: (30.0, 54.0, 3.6)},  # longitude missing
        {1: "N", 2: (0.0, 0.0, 0.0), 3: "E", 4: (0.0, 0.0, 0.0)},  # no signal
        {1: "N", 2: (95.0, 0.0, 0.0), 3: "E", 4: (75.0, 0.0, 0.0)},  # impossible
    ],
)
def test_no_usable_position(gps):
    assert read_gps(photo_with_gps(gps)) is None
