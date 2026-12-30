"""Client of PVGIS, the free solar database of the EU Joint Research Centre."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
import json
import logging
import math
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

API_URL = "https://re.jrc.ec.europa.eu/api/v5_3"
# Reanalysis database: coarser, but it covers the whole world.
FALLBACK_DATABASE = "PVGIS-ERA5"
TIMEOUT = aiohttp.ClientTimeout(total=45)


class PvgisError(Exception):
    """PVGIS gave no data. The code is `unavailable`, `not_covered` or `bad_answer`."""

    def __init__(self, code: str, detail: str = "") -> None:
        """Keep the code for the card and the detail for the log."""
        super().__init__(detail or code)
        self.code = code


@dataclass(frozen=True, slots=True, kw_only=True)
class PvgisPlane:
    """Production of 1 kWp on one plane, before system losses."""

    monthly: list[float]  # long-term mean, kWh per month
    hourly: list[tuple[datetime, float]]  # one real year, kWh per UTC hour
    temperature: list[tuple[datetime, float]]  # °C in the same hours
    database: str
    year: int


async def _async_get(
    session: aiohttp.ClientSession, tool: str, params: dict[str, Any]
) -> dict[str, Any]:
    """Call one tool. A place outside the database raises `not_covered`."""
    try:
        # During maintenance PVGIS redirects every call to a web page.
        async with session.get(
            f"{API_URL}/{tool}", params=params, timeout=TIMEOUT, allow_redirects=False
        ) as response:
            status, body = response.status, await response.text()
            moved_to = response.headers.get("Location")
    except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
        raise PvgisError("unavailable", type(err).__name__) from err
    if status == HTTPStatus.BAD_REQUEST:
        raise PvgisError("not_covered", body[:200])
    if status != HTTPStatus.OK:
        raise PvgisError(
            "unavailable", f"HTTP {status}" + (f", see {moved_to}" if moved_to else "")
        )
    try:
        return await asyncio.to_thread(json.loads, body)
    except ValueError as err:
        raise PvgisError("bad_answer", "not JSON") from err


def _number(value: Any) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def _parse(monthly: dict[str, Any], series: dict[str, Any], year: int) -> PvgisPlane:
    try:
        months = sorted(monthly["outputs"]["monthly"]["fixed"], key=lambda m: m["month"])
        rows = [
            (
                datetime.strptime(row["time"][:11], "%Y%m%d:%H").replace(tzinfo=UTC),
                max(0.0, _number(row["P"])) / 1000,
                _number(row["T2m"]),
            )
            for row in series["outputs"]["hourly"]
        ]
        energy = [max(0.0, _number(month["E_m"])) for month in months]
        database = str(monthly["inputs"]["meteo_data"]["radiation_db"])
    except (KeyError, TypeError, ValueError) as err:
        raise PvgisError("bad_answer", type(err).__name__) from err
    if len(energy) != 12 or len(rows) != 8760:
        raise PvgisError("bad_answer", f"{len(energy)} months, {len(rows)} hours")
    return PvgisPlane(
        monthly=energy,
        hourly=[(moment, power) for moment, power, _ in rows],
        temperature=[(moment, celsius) for moment, _, celsius in rows],
        database=database,
        year=year,
    )


async def async_fetch_plane(
    session: aiohttp.ClientSession,
    latitude: float,
    longitude: float,
    tilt: int,
    azimuth: int,
) -> PvgisPlane:
    """Return the production of 1 kWp. The azimuth is a compass bearing: 180 is south."""
    params: dict[str, Any] = {
        "lat": latitude,
        "lon": longitude,
        "peakpower": 1,
        "loss": 0,
        "angle": tilt,
        "aspect": azimuth - 180,
        "outputformat": "json",
    }
    try:
        monthly = await _async_get(session, "PVcalc", params)
    except PvgisError as err:
        if err.code != "not_covered":
            raise
        _LOGGER.debug("Default database refused, trying %s: %s", FALLBACK_DATABASE, err)
        params["raddatabase"] = FALLBACK_DATABASE
        monthly = await _async_get(session, "PVcalc", params)
    try:
        meteo = monthly["inputs"]["meteo_data"]
        # The hourly year comes from the same database, and has 365 days.
        params["raddatabase"] = meteo["radiation_db"]
        year = int(meteo["year_max"])
    except (KeyError, TypeError, ValueError) as err:
        raise PvgisError("bad_answer", type(err).__name__) from err
    if year % 4 == 0:
        year -= 1
    series = await _async_get(
        session,
        "seriescalc",
        {**params, "pvcalculation": 1, "startyear": year, "endyear": year},
    )
    return await asyncio.to_thread(_parse, monthly, series, year)
