"""One local calendar year of hourly values.

Every series of the planner has 8760 values: day of a 365 day year (29 February is
left out) times 24, plus the hour on the house's clock.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta, tzinfo
from itertools import accumulate
from statistics import fmean

from .const import DAYS, HOURS

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
_MONTH_START = (0, *accumulate(MONTH_DAYS))
MONTH_OF_DAY = tuple(month for month, days in enumerate(MONTH_DAYS) for _ in range(days))


def hour_index(local: datetime) -> int | None:
    """Return the position of a local time, or None on 29 February."""
    if local.month == 2 and local.day == 29:
        return None
    return (_MONTH_START[local.month - 1] + local.day - 1) * 24 + local.hour


def to_local_year(rows: Iterable[tuple[datetime, float]], tz: tzinfo) -> list[float | None]:
    """Place UTC hours on the local year. Hours met twice are averaged."""
    total = [0.0] * HOURS
    count = [0] * HOURS
    for moment, value in rows:
        if (index := hour_index(moment.astimezone(tz))) is not None:
            total[index] += value
            count[index] += 1
    return [total[i] / count[i] if count[i] else None for i in range(HOURS)]


def fill_gaps(values: Sequence[float | None]) -> list[float]:
    """Fill missing hours with the mean of the same hour, of the same month if there is one."""
    by_month: dict[tuple[int, int], list[float]] = {}
    by_hour: dict[int, list[float]] = {}
    for index, value in enumerate(values):
        if value is not None:
            hour = index % 24
            by_month.setdefault((MONTH_OF_DAY[index // 24], hour), []).append(value)
            by_hour.setdefault(hour, []).append(value)
    month_mean = {key: fmean(items) for key, items in by_month.items()}
    hour_mean = {key: fmean(items) for key, items in by_hour.items()}
    return [
        value
        if value is not None
        else month_mean.get((MONTH_OF_DAY[index // 24], index % 24), hour_mean.get(index % 24, 0.0))
        for index, value in enumerate(values)
    ]


def scale_months(values: Sequence[float], targets: Sequence[float]) -> list[float]:
    """Scale each month so that it adds up to its target. An empty month stays empty."""
    result = list(values)
    for month, target in enumerate(targets):
        start, end = _MONTH_START[month] * 24, _MONTH_START[month + 1] * 24
        if total := sum(values[start:end]):
            result[start:end] = [value * target / total for value in values[start:end]]
    return result


def month_sums(values: Sequence[float]) -> list[float]:
    """Return the twelve monthly totals."""
    return [
        sum(values[_MONTH_START[month] * 24 : _MONTH_START[month + 1] * 24]) for month in range(12)
    ]


def utc_hours(year: int) -> list[datetime]:
    """Return the start of each hour of a non leap year, in UTC."""
    start = datetime(year, 1, 1, tzinfo=UTC)
    return [start + timedelta(hours=hour) for hour in range(DAYS * 24)]
