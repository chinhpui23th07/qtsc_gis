"""Minute samples for the demo using NOAA's approximate solar equations.

https://gml.noaa.gov/grad/solcalc/solareqns.PDF
Azimuth is clockwise from true north. Elevation is geometric, without refraction.
"""

from calendar import isleap
from datetime import datetime
from math import asin, atan2, cos, degrees, pi, radians, sin


def solar_angles(instant: datetime, longitude: float, latitude: float) -> tuple[float, float]:
    offset = instant.utcoffset()
    if offset is None or not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError("Expected a local time with UTC offset and a WGS84 position.")
    minutes = instant.hour * 60 + instant.minute + instant.second / 60
    year_days = 366 if isleap(instant.year) else 365
    gamma = 2 * pi / year_days * (instant.timetuple().tm_yday - 1 + (minutes - 720) / 1440)
    eq = 229.18 * (0.000075 + 0.001868 * cos(gamma) - 0.032077 * sin(gamma)
                   - 0.014615 * cos(2 * gamma) - 0.040849 * sin(2 * gamma))
    dec = (0.006918 - 0.399912 * cos(gamma) + 0.070257 * sin(gamma)
           - 0.006758 * cos(2 * gamma) + 0.000907 * sin(2 * gamma)
           - 0.002697 * cos(3 * gamma) + 0.00148 * sin(3 * gamma))
    hour = radians((minutes + eq + 4 * longitude - offset.total_seconds() / 60) / 4 - 180)
    lat = radians(latitude)
    up = sin(lat) * sin(dec) + cos(lat) * cos(dec) * cos(hour)
    east = -cos(dec) * sin(hour)
    north = cos(lat) * sin(dec) - sin(lat) * cos(dec) * cos(hour)
    return degrees(atan2(east, north)) % 360, degrees(asin(max(-1, min(1, up))))
