"""Measured consumption of the house, from the long-term statistics of the recorder."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from typing import Any

from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.helpers.recorder import get_instance
from homeassistant.util import dt as dt_util

from ..energy_prefs import async_get_energy_sources
from .calendar_year import fill_gaps, to_local_year
from .const import CONF_ANNUAL_CONSUMPTION, CONF_EV_ENTITY, DAYS, HOURS

MIN_DAYS = 14
# A replaced or reset meter can add years of energy to one hour.
MAX_KWH_PER_HOUR = 100

# A house with people at home in the evening; used only without measurements.
_TYPICAL_DAY = (
    0.65, 0.60, 0.55, 0.52, 0.52, 0.55, 0.75, 0.85, 0.95, 1.05, 1.10, 1.15,
    1.30, 1.20, 1.10, 1.10, 1.10, 1.15, 1.25, 1.35, 1.25, 1.10, 0.95, 0.80,
)  # fmt: skip


@dataclass(slots=True)
class PlannerSources:
    """Statistic ids of each energy flow of the house."""

    grid_import: list[str] = field(default_factory=list)
    grid_export: list[str] = field(default_factory=list)
    solar: list[str] = field(default_factory=list)
    battery_out: list[str] = field(default_factory=list)
    battery_in: list[str] = field(default_factory=list)
    home: list[str] = field(default_factory=list)
    ev: list[str] = field(default_factory=list)

    @property
    def load(self) -> dict[str, int]:
        """Return the statistics that add up to the consumption, with their sign."""
        if self.home:
            return dict.fromkeys(self.home, 1)
        if not self.grid_import:
            return {}
        return {
            **dict.fromkeys([*self.grid_import, *self.solar, *self.battery_out], 1),
            **dict.fromkeys([*self.grid_export, *self.battery_in], -1),
        }


async def async_find_sources(
    hass: HomeAssistant, config: Mapping[str, Any], settings: Mapping[str, Any]
) -> PlannerSources:
    """Use the sensors of the integration, and the Energy dashboard for the rest."""
    dashboard = await async_get_energy_sources(hass)
    ev = settings.get(CONF_EV_ENTITY)
    return PlannerSources(
        grid_import=config["grid_import_entities"] or dashboard.grid_import,
        grid_export=config["grid_export_entities"] or dashboard.grid_export,
        solar=config["solar_production_entities"] or dashboard.solar,
        battery_out=dashboard.battery_out,
        battery_in=dashboard.battery_in,
        home=dashboard.home,
        ev=[ev] if ev else [],
    )


def _combine(
    rows: Mapping[str, list[Any]], signs: Mapping[str, int], required: Iterable[str]
) -> list[tuple[datetime, float]]:
    """Add up the statistics hour by hour, only where a required one was measured."""
    total: dict[float, float] = {}
    needed: set[float] = set()
    required = set(required)
    for statistic_id, sign in signs.items():
        for row in rows.get(statistic_id, ()):
            change = row.get("change")
            if change is None or not 0 <= change <= MAX_KWH_PER_HOUR:
                continue
            total[row["start"]] = total.get(row["start"], 0.0) + sign * change
            if statistic_id in required:
                needed.add(row["start"])
    return [(dt_util.utc_from_timestamp(start), max(0.0, total[start])) for start in sorted(needed)]


def _measured_days(year: list[float | None]) -> int:
    return sum(
        any(value is not None for value in year[day * 24 : day * 24 + 24]) for day in range(DAYS)
    )


def _build(
    rows: Mapping[str, list[Any]], sources: PlannerSources, annual: float, tz: tzinfo
) -> dict[str, Any]:
    """Turn the statistics into the hourly year the card simulates."""

    def year(signs: Mapping[str, int], required: Iterable[str]) -> list[float | None]:
        return to_local_year(_combine(rows, signs, required), tz)

    def rounded(values: Iterable[float | None]) -> list[float | None]:
        return [None if value is None else round(value, 3) for value in values]

    load = year(sources.load, sources.home or sources.grid_import)
    days = _measured_days(load)
    if days < MIN_DAYS:
        scale = annual / DAYS / sum(_TYPICAL_DAY)
        return {
            "measured_days": 0,
            "load": rounded(_TYPICAL_DAY[index % 24] * scale for index in range(HOURS)),
            "ev": None,
            "solar": None,
        }
    solar = year(dict.fromkeys(sources.solar, 1), sources.solar)
    ev = year(dict.fromkeys(sources.ev, 1), sources.ev)
    has_ev = any(ev)
    filled = fill_gaps(load)
    return {
        "measured_days": days,
        "load": rounded(filled),
        "ev": rounded(min(a, b) for a, b in zip(fill_gaps(ev), filled, strict=True))
        if has_ev
        else None,
        "solar": rounded(solar) if any(solar) and _measured_days(solar) >= MIN_DAYS else None,
    }


async def async_read_usage(
    hass: HomeAssistant, sources: PlannerSources, settings: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the last 365 days of consumption, solar production and car charging."""
    ids = {*sources.load, *sources.solar, *sources.ev}
    rows: dict[str, list[Any]] = {}
    if ids and "recorder" in hass.config.components:
        end = dt_util.start_of_local_day()
        rows = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            end - timedelta(days=DAYS),
            end,
            ids,
            "hour",
            {"energy": "kWh"},
            {"change"},
        )
    return await hass.async_add_executor_job(
        _build,
        rows,
        sources,
        settings[CONF_ANNUAL_CONSUMPTION],
        dt_util.get_default_time_zone(),
    )
