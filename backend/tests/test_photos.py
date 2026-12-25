"""Tests for reading uploaded photos."""

from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image

from backend.exif import GPS_INFO
from backend.photos import MAX_SIDE, ORIENTATION, read_photo, to_jpeg


def upload(image: Image.Image, format: str = "JPEG", **options) -> UploadFile:
    file = BytesIO()
    image.save(file, format, **options)
    file.seek(0)
    return UploadFile(file)


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP"])
def test_allowed_formats(format):
    photo = read_photo(upload(Image.new("RGB", (80, 60), "red"), format))
    assert (photo.original_width, photo.original_height) == (80, 60)
    assert photo.pixels.shape == (60, 80, 3)
    assert photo.pixels[30, 40, 2] > 200  # red is the last channel in BGR


def test_big_photo_is_made_smaller():
    photo = read_photo(upload(Image.new("RGB", (4000, 3000))))
    assert (photo.original_width, photo.original_height) == (4000, 3000)
    assert photo.pixels.shape == (1200, MAX_SIDE, 3)


def test_sideways_phone_photo_is_turned():
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # "turn me 90 degrees"
    photo = read_photo(upload(Image.new("RGB", (400, 300)), exif=exif))
    assert (photo.original_width, photo.original_height) == (300, 400)
    assert photo.pixels.shape == (400, 300, 3)


def test_gif_is_refused():
    with pytest.raises(HTTPException) as error:
        read_photo(upload(Image.new("RGB", (20, 20)), "GIF"))
    assert error.value.status_code == 415


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP"])
def test_damaged_photo_is_refused(format):
    good = upload(Image.effect_noise((400, 400), 50).convert("RGB"), format).file.read()
    with pytest.raises(HTTPException) as error:
        read_photo(UploadFile(BytesIO(good[: len(good) // 2])))
    assert error.value.status_code == 415


def test_huge_jpeg_is_fine_because_it_opens_at_half_size():
    photo = read_photo(upload(Image.new("RGB", (8000, 6000))))  # 48 megapixels
    assert (photo.original_width, photo.original_height) == (8000, 6000)
    assert photo.pixels.shape == (1200, 1600, 3)


def test_too_many_pixels_is_refused():
    # One flat colour compresses so well that the file is tiny. We cut the file
    # off: a 413 (not 415) proves that we refuse it before unpacking it.
    file = upload(Image.new("L", (10_000, 7_000)), "PNG").file.read()
    with pytest.raises(HTTPException) as error:
        read_photo(UploadFile(BytesIO(file[: len(file) // 2])))
    assert error.value.status_code == 413


def test_stored_jpeg_has_no_gps():
    exif = Image.Exif()
    exif[GPS_INFO] = {1: "N", 2: (30.0, 54.0, 0.0), 3: "E", 4: (75.0, 51.0, 0.0)}
    photo = read_photo(upload(Image.new("RGB", (50, 50)), exif=exif))
    assert photo.gps == {"latitude": 30.9, "longitude": 75.85}

    stored = Image.open(BytesIO(to_jpeg(photo.pixels)))
    assert stored.format == "JPEG"
    assert len(stored.getexif()) == 0


@pytest.mark.parametrize("exif", [b"Exif\0\0garbage", b"Exif\0\0II*\0\xff\xff\xff\x7f", b"nonsense"])
def test_broken_extra_information_does_not_matter(exif):
    # Some apps write damaged EXIF data. The picture itself is still fine.
    photo = read_photo(upload(Image.new("RGB", (400, 300)), exif=exif))
    assert photo.pixels.shape == (300, 400, 3)
    assert photo.gps is None
