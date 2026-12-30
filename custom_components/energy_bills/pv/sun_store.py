"""Hourly production of each plane, kept on disk so that PVGIS is asked once a year."""

from __future__ import annotations

import asyncio
from datetime import timedelta, tzinfo
import logging
import time
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from .calendar_year import fill_gaps, month_sums, scale_months, to_local_year
from .pvgis import PvgisError, PvgisPlane, async_fetch_plane
from .sun_estimate import estimate_plane, estimate_temperature, plane_from_yields

_LOGGER = logging.getLogger(__name__)

MAX_AGE = timedelta(days=365).total_seconds()
MAX_PLANES = 80
RETRY_AFTER = timedelta(minutes=30).total_seconds()


def _pack(monthly: list[float], hourly: list[float], **extra: Any) -> dict[str, Any]:
    """Round to what the card needs: Wh per hour."""
    return {
        "monthly": [round(value, 2) for value in monthly],
        "hourly": [round(value * 1000) for value in hourly],
        **extra,
    }


def _from_pvgis(plane: PvgisPlane, tz: tzinfo) -> dict[str, Any]:
    hourly = fill_gaps(to_local_year(plane.hourly, tz))
    temperature = fill_gaps(to_local_year(plane.temperature, tz))
    return _pack(
        plane.monthly,
        scale_months(hourly, plane.monthly),
        temperature=[round(value, 1) for value in temperature],
        source="pvgis",
        database=plane.database,
        year=plane.year,
        fetched=time.time(),
    )


def _estimated(
    latitude: float,
    longitude: float,
    tilt: int,
    azimuth: int,
    tz: tzinfo,
    yields: list[float] | None,
) -> dict[str, Any]:
    if yields:
        hourly = plane_from_yields(latitude, longitude, tilt, azimuth, tz, yields)
    else:
        hourly = estimate_plane(latitude, longitude, tilt, azimuth, tz)
    return _pack(
        month_sums(hourly),
        hourly,
        temperature=[round(value, 1) for value in estimate_temperature(latitude)],
        source="manual" if yields else "estimate",
    )


class SunStore:
    """Return the production of a plane from disk, PVGIS or an estimate, in this order."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing is read before the first request."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.pv_sun")
        self._planes: dict[str, dict[str, Any]] | None = None
        self._lock = asyncio.Lock()
        self._retry_at = 0.0
        self._error: str | None = None

    async def async_get(
        self, tilt: int, azimuth: int, yields: list[float] | None = None
    ) -> dict[str, Any]:
        """Return monthly and hourly production of 1 kWp, with `error` if it is a guess."""
        # Two decimals, about 1 km: enough for the sun, and PVGIS need not know the house.
        latitude = round(self._hass.config.latitude, 2)
        longitude = round(self._hass.config.longitude, 2)
        zone = self._hass.config.time_zone
        tz = dt_util.get_time_zone(zone) or dt_util.UTC
        azimuth %= 360
        if yields:
            return await self._hass.async_add_executor_job(
                _estimated, latitude, longitude, tilt, azimuth, tz, yields
            )

        key = f"{latitude},{longitude},{zone},{tilt},{azimuth}"
        async with self._lock:  # one call at a time: PVGIS is a free public service
            if self._planes is None:
                self._planes = (await self._store.async_load() or {}).get("planes", {})
            known = self._planes.get(key)
            if known and time.time() - known["fetched"] < MAX_AGE:
                return known
            if time.monotonic() >= self._retry_at:
                try:
                    return await self._async_fetch(key, latitude, longitude, tilt, azimuth, tz)
                except PvgisError as err:
                    _LOGGER.warning("No solar data from PVGIS: %s", err)
                    self._error = err.code
                    self._retry_at = time.monotonic() + RETRY_AFTER
        if known:
            return known
        estimate = await self._hass.async_add_executor_job(
            _estimated, latitude, longitude, tilt, azimuth, tz, None
        )
        return {**estimate, "error": self._error}

    async def async_remove(self) -> None:
        """Forget every plane, in memory and on disk."""
        async with self._lock:
            self._planes = None
            await self._store.async_remove()

    async def _async_fetch(
        self,
        key: str,
        latitude: float,
        longitude: float,
        tilt: int,
        azimuth: int,
        tz: tzinfo,
    ) -> dict[str, Any]:
        session: aiohttp.ClientSession = async_get_clientsession(self._hass)
        plane = await async_fetch_plane(session, latitude, longitude, tilt, azimuth)
        packed = await self._hass.async_add_executor_job(_from_pvgis, plane, tz)
        assert self._planes is not None
        self._planes[key] = packed
        for old in sorted(self._planes, key=lambda k: self._planes[k]["fetched"])[:-MAX_PLANES]:
            del self._planes[old]
        await self._store.async_save({"planes": self._planes})
        return packed
