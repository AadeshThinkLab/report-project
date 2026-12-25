"""Reads the GPS position that a phone may hide inside a photo (EXIF data).

EXIF is extra information saved in the image file: camera, date and sometimes
the place. Many phones and apps remove the place for privacy, so "no GPS" is
normal and never an error. The citizen can then pick the place on the map.
"""

import logging
from math import isfinite

from PIL import Image

logger = logging.getLogger("civiclens.exif")

# The numbers that the EXIF standard uses for these fields.
GPS_INFO = 0x8825
LATITUDE_REF, LATITUDE, LONGITUDE_REF, LONGITUDE = 1, 2, 3, 4


def to_decimal(degrees_minutes_seconds, ref: str) -> float:
    """Convert 30 deg 54' 3.6" N to 30.901.

    There are 60 minutes in a degree and 3600 seconds in a degree.
    South and West are negative numbers.
    """
    degrees, minutes, seconds = (float(part) for part in degrees_minutes_seconds)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if ref in ("S", "W") else value


def read_gps(image: Image.Image) -> dict | None:
    """Return {"latitude": ..., "longitude": ...}, or None if there is none."""
    try:
        gps = image.getexif().get_ifd(GPS_INFO)
        if LATITUDE not in gps or LONGITUDE not in gps:
            return None
        latitude = to_decimal(gps[LATITUDE], gps.get(LATITUDE_REF, "N"))
        longitude = to_decimal(gps[LONGITUDE], gps.get(LONGITUDE_REF, "E"))
    except Exception as error:
        # EXIF comes from thousands of phone models and can be broken in many
        # ways. A photo without a position is still a good photo.
        logger.info("Could not read the GPS data: %s", error)
        return None

    # Some phones write nonsense when they have no GPS signal.
    if not (isfinite(latitude) and isfinite(longitude)):
        return None
    if abs(latitude) > 90 or abs(longitude) > 180:
        return None
    if latitude == 0 and longitude == 0:
        return None

    return {"latitude": round(latitude, 6), "longitude": round(longitude, 6)}
