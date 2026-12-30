"""Time-of-use bands: which band every hour of the week belongs to."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from .const import (
    CONF_DAYS,
    CONF_END,
    CONF_NAME,
    CONF_PERIODS,
    CONF_START,
    WEEKDAYS,
)

type WeekGrid = list[list[str]]  # [weekday, Monday first][hour] -> band name


def minutes(value: str) -> int:
    """Return the minutes since midnight of HH:MM or HH:MM:SS."""
    hours, mins = value.split(":")[:2]
    return int(hours) * 60 + int(mins)


def _covers(period: Mapping[str, Any], weekday: int, minute: int) -> bool:
    start, end = minutes(period[CONF_START]), minutes(period[CONF_END])
    days = period.get(CONF_DAYS) or WEEKDAYS
    today, yesterday = WEEKDAYS[weekday], WEEKDAYS[weekday - 1]
    if start < end:
        return today in days and start <= minute < end
    # The period ends at midnight or on the next day.
    return (today in days and minute >= start) or (yesterday in days and minute < end)


def build_week(bands: Sequence[Mapping[str, Any]]) -> WeekGrid:
    """Return the band of each hour of the week, or an empty grid without bands.

    Hours that no period covers belong to the first band without periods, or to the last band.
    """
    if not bands:
        return []
    rest = next((b for b in bands if not b.get(CONF_PERIODS)), bands[-1])[CONF_NAME]
    return [
        [
            next(
                (
                    band[CONF_NAME]
                    for band in bands
                    for period in band.get(CONF_PERIODS) or ()
                    # The middle of the hour, for periods that start at half past.
                    if _covers(period, weekday, hour * 60 + 30)
                ),
                rest,
            )
            for hour in range(24)
        ]
        for weekday in range(7)
    ]


def current_band(bands: Sequence[Mapping[str, Any]], now: datetime) -> str | None:
    """Return the band of this very minute."""
    if not bands:
        return None
    minute = now.hour * 60 + now.minute
    for band in bands:
        if any(_covers(p, now.weekday(), minute) for p in band.get(CONF_PERIODS) or ()):
            return band[CONF_NAME]
    return next((b for b in bands if not b.get(CONF_PERIODS)), bands[-1])[CONF_NAME]
