"""Rough production of a plane from the position of the sun.

Used when PVGIS cannot answer, and to spread monthly yields typed by hand over the
hours. It knows nothing about local climate, so expect errors of 25 percent.
"""

from __future__ import annotations

from datetime import datetime, tzinfo
from math import cos, exp, pi, radians, sin

from .calendar_year import (
    MONTH_OF_DAY,
    fill_gaps,
    month_sums,
    scale_months,
    to_local_year,
    utc_hours,
)
from .const import DEFAULT_TILT

_YEAR = 2023
# Clear and dull days follow each other; the mean is 1.
_WEATHER = (0.22, 0.35, 0.72, 1.15, 1.38, 1.42, 1.28, 0.96, 1.34, 1.18)
_PERFORMANCE = 0.9  # heat, reflection and dirt, like PVGIS without system losses
_ALBEDO = 0.2


def _declination(day: int) -> float:
    return radians(23.45) * sin(2 * pi * (day + 285) / 365)


def equator_azimuth(latitude: float) -> int:
    """Return the compass bearing that faces the equator."""
    return 180 if latitude >= 0 else 0


def _winterness(latitude: float, day: int) -> float:
    """0 at midsummer, 1 at midwinter; it fades towards the equator."""
    side = 1 if latitude >= 0 else -1
    season = (1 - side * _declination(day) / radians(23.45)) / 2
    return season * min(1.0, abs(latitude) / 45)


def _power(
    latitude: float, longitude: float, tilt: float, azimuth: float, moment: datetime
) -> float:
    """Return the kW of 1 kWp in the middle of the hour that starts at `moment`."""
    day = moment.timetuple().tm_yday - 1
    lat, dec = radians(latitude), _declination(day)
    hour_angle = radians((moment.hour + 0.5 + longitude / 15 - 12) * 15)
    height = sin(lat) * sin(dec) + cos(lat) * cos(dec) * cos(hour_angle)
    if height <= 0.02:
        return 0.0
    # Sun as a vector: east, north, up.
    east = -cos(dec) * sin(hour_angle)
    north = cos(lat) * sin(dec) - sin(lat) * cos(dec) * cos(hour_angle)
    slope, bearing = radians(tilt), radians(azimuth)
    facing = max(
        0.0,
        height * cos(slope) + sin(slope) * (east * sin(bearing) + north * cos(bearing)),
    )
    sky = min(
        1.0,
        (0.9 - 0.2 * _winterness(latitude, day)) * _WEATHER[day * 7 % len(_WEATHER)],
    )
    horizontal = 1.098 * height * exp(-0.059 / height) * sky  # Haurwitz clear sky, kW/m²
    diffuse = horizontal * max(0.2, 1 - 0.85 * sky)
    beam = min((horizontal - diffuse) / height, 1.0)
    plane = (
        beam * facing + diffuse * (1 + cos(slope)) / 2 + horizontal * _ALBEDO * (1 - cos(slope)) / 2
    )
    return plane * _PERFORMANCE


def estimate_plane(
    latitude: float, longitude: float, tilt: int, azimuth: int, tz: tzinfo
) -> list[float]:
    """Return the hourly kWh of 1 kWp on the local year, before system losses."""
    return fill_gaps(
        to_local_year(
            (
                (moment, _power(latitude, longitude, tilt, azimuth, moment))
                for moment in utc_hours(_YEAR)
            ),
            tz,
        )
    )


def plane_from_yields(
    latitude: float,
    longitude: float,
    tilt: int,
    azimuth: int,
    tz: tzinfo,
    yields: list[float],
) -> list[float]:
    """Return the hourly kWh when the yields of the reference plane are known.

    The reference plane faces the equator at 30 degrees; others change in proportion.
    """
    plane = estimate_plane(latitude, longitude, tilt, azimuth, tz)
    reference = month_sums(
        estimate_plane(latitude, longitude, DEFAULT_TILT, equator_azimuth(latitude), tz)
    )
    return scale_months(
        plane,
        [
            known * own / ref if ref else 0.0
            for known, own, ref in zip(yields, month_sums(plane), reference, strict=True)
        ],
    )


def estimate_temperature(latitude: float) -> list[float]:
    """Return a plausible outdoor temperature for the latitude, hour by hour."""
    distance = abs(latitude)
    mean = 27 - 0.48 * max(0.0, distance - 15)
    side = 1 if latitude >= 0 else -1
    return [
        mean
        # The air is warmest and coldest a month after the sun.
        + side * 0.22 * distance * _declination(day - 30) / radians(23.45)
        + 4.5 * cos(2 * pi * (hour - 15) / 24)
        for day in range(len(MONTH_OF_DAY))
        for hour in range(24)
    ]
