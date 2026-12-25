"""Turns an uploaded file into a photo we can safely use.

Steps: check the size -> check that it really is a photo -> read the GPS ->
make it smaller -> turn it the right way up.
"""

from dataclasses import dataclass
from io import BytesIO

import cv2
import imagehash
import numpy as np
from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps

from backend.config import MAX_UPLOAD_MB
from backend.exif import read_gps

ALLOWED_FORMATS = ["JPEG", "PNG", "WEBP"]

# We keep photos at most this wide or high. It is enough to see the problem,
# and it saves memory and database space.
MAX_SIDE = 1600

# A small file can still hold a gigantic picture that would fill the server's
# memory. 60 million pixels allows the 50-megapixel mode of phones.
MAX_PIXELS = 60_000_000

JPEG_QUALITY = 85

# Phones save sideways photos plus a note "please rotate me". That note is the
# EXIF field 0x0112. The values 5 to 8 mean width and height are swapped.
ORIENTATION = 0x0112
SIDEWAYS = (5, 6, 7, 8)


@dataclass
class Photo:
    pixels: np.ndarray  # the resized photo, the way OpenCV wants it (BGR)
    original_width: int  # size before we made it smaller
    original_height: int
    gps: dict | None
    photo_hash: str  # fingerprint, used to find duplicates


def read_photo(upload: UploadFile) -> Photo:
    """Check and open an uploaded photo. Raises error 413 or 415."""
    # 1. Size. We read one byte more than allowed: if that byte exists, the
    #    file is too big, and we never load a huge file into memory.
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    data = upload.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The photo is bigger than {MAX_UPLOAD_MB} MB")

    # 2. Type. A file name or Content-Type can lie, so we open the file.
    #    Image.open only reads the header, not all the pixels yet.
    not_a_photo = HTTPException(415, "Please upload a JPEG, PNG or WebP photo")
    too_many_pixels = HTTPException(413, "The photo has too many pixels")
    try:
        image = Image.open(BytesIO(data), formats=ALLOWED_FORMATS)
    except Image.DecompressionBombError:
        raise too_many_pixels
    except Exception:
        raise not_a_photo
    if image.width * image.height > MAX_PIXELS:
        raise too_many_pixels

    # 3. Read the extra information before resizing throws it away.
    gps = read_gps(image)
    width, height = image.size
    if image.getexif().get(ORIENTATION) in SIDEWAYS:
        width, height = height, width

    # 4. Shrink, rotate, and make sure we have plain red-green-blue.
    try:
        image.thumbnail((MAX_SIDE, MAX_SIDE))  # keeps the shape, never enlarges
        image = ImageOps.exif_transpose(image).convert("RGB")
    except Exception:  # for example: the file was cut off halfway
        raise not_a_photo

    return Photo(
        pixels=cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR),
        original_width=width,
        original_height=height,
        gps=gps,
        photo_hash=str(imagehash.phash(image)),
    )


def to_jpeg(pixels: np.ndarray) -> bytes:
    """Pixels -> JPEG file bytes. The result has no EXIF, so no hidden GPS."""
    _, jpeg = cv2.imencode(".jpg", pixels, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    return jpeg.tobytes()
