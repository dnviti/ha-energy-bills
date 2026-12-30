"""Readings of meters, prices and heating from Home Assistant."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import logging
from statistics import fmean
from typing import Any, Final

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .bands import build_week, current_band
from .const import (
    CONF_GAS_MARKET_PRICE_ENTITY,
    CONF_GAS_METER_ENTITIES,
    CONF_GAS_UNIT,
    CONF_GRID_EXPORT_ENTITIES,
    CONF_GRID_IMPORT_ENTITIES,
    CONF_MARKET_PRICE_ENTITY,
    CONF_NAME,
    CONF_PRICE,
    CONF_SHIFTABLE_DEVICES,
    CONF_SOLAR_PRODUCTION_ENTITIES,
)
from .energy_prefs import EnergySources, async_get_energy_sources
from .forecast import Telemetry, add_months
from .heating import async_read_heating
from .models import parse_optional_float
from .units import CUBIC_METERS, KWH, price_per_unit

_LOGGER = logging.getLogger(__name__)

CACHE_TIME: Final = timedelta(hours=6)
HOURLY_DAYS: Final = 90
PRICE_DAYS: Final = 30
MIN_PRICE_DAYS: Final = 7
MIN_DEVICE_KWH: Final = 1.0
_UNITS: Final = {"energy": KWH, "volume": CUBIC_METERS}


@dataclass(frozen=True, slots=True)
class Price:
    """A market price: a mean if there is enough history, or that of this moment."""

    value: float | None = None
    now: float | None = None
    is_average: bool = False
    unreadable: str | None = None


type Changes = dict[str, dict[datetime, float]]  # statistic -> start -> how much it grew


def meters(config: Mapping[str, Any], sources: EnergySources) -> dict[str, list[str]]:
    """Return the meters in use: the chosen ones, or those of the Energy dashboard."""
    return {
        "import": config[CONF_GRID_IMPORT_ENTITIES] or sources.grid_import,
        "export": config[CONF_GRID_EXPORT_ENTITIES] or sources.grid_export,
        "solar": config[CONF_SOLAR_PRODUCTION_ENTITIES] or sources.solar,
        "gas": config[CONF_GAS_METER_ENTITIES] or sources.gas,
        "battery_in": sources.battery_in,
        "battery_out": sources.battery_out,
    }


def _merge(changes: Changes, statistics: Iterable[str]) -> dict[datetime, float]:
    """Add up several meters."""
    out: dict[datetime, float] = {}
    for statistic in statistics:
        for start, value in changes.get(statistic, {}).items():
            out[start] = out.get(start, 0.0) + value
    return out


class TelemetryReader:
    """Read what the forecasts need. Long queries are kept for some hours."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with an empty cache."""
        self._hass = hass
        self._cache: tuple[datetime, Any, dict[str, Any]] | None = None

    async def _async_changes(
        self, start: datetime, end: datetime, statistics: Iterable[str], period: str
    ) -> Changes:
        """Return how much every meter grew, in kWh or m³."""
        wanted = set(statistics)
        if not wanted or start >= end:
            return {}
        rows = await get_instance(self._hass).async_add_executor_job(
            statistics_during_period, self._hass, start, end, wanted, period, _UNITS, {"change"}
        )
        return {
            statistic: {
                dt_util.as_local(dt_util.utc_from_timestamp(row["start"])): max(
                    0.0, row.get("change") or 0.0
                )
                for row in items
            }
            for statistic, items in rows.items()
        }

    async def _async_gas_factors(
        self, statistics: Sequence[str], gas_unit: str, kwh_per_m3: float
    ) -> dict[str, float]:
        """Return what turns kWh or m³ of each gas meter into the unit of the home."""
        if not statistics:
            return {}
        found = await get_instance(self._hass).async_add_executor_job(
            lambda: get_metadata(self._hass, statistic_ids=set(statistics))
        )
        factors = {}
        for statistic, (_, metadata) in found.items():
            measured = KWH if metadata.get("unit_class") == "energy" else CUBIC_METERS
            if measured == gas_unit:
                factors[statistic] = 1.0
            else:
                factors[statistic] = kwh_per_m3 if gas_unit == KWH else 1 / kwh_per_m3
        return factors

    async def _async_mean_prices(
        self, entities: set[str], now: datetime
    ) -> dict[str, tuple[float, str | None]]:
        """Return mean and unit of the last 30 days, for the sensors with enough history."""
        if not entities:
            return {}
        instance = get_instance(self._hass)
        rows = await instance.async_add_executor_job(
            statistics_during_period,
            self._hass,
            now - timedelta(days=PRICE_DAYS),
            now,
            entities,
            "day",
            None,
            {"mean"},
        )
        found = await instance.async_add_executor_job(
            lambda: get_metadata(self._hass, statistic_ids=entities)
        )
        means = {
            entity_id: [row["mean"] for row in items if row.get("mean") is not None]
            for entity_id, items in rows.items()
        }
        return {
            entity_id: (fmean(values), found[entity_id][1]["unit_of_measurement"])
            for entity_id, values in means.items()
            if len(values) >= MIN_PRICE_DAYS and entity_id in found
        }

    def _price(
        self,
        entity_id: str | None,
        means: Mapping[str, tuple[float, str | None]],
        target: str = KWH,
        kwh_per_m3: float = 1.0,
    ) -> Price:
        """Return the price of a sensor per kWh, or per unit of gas."""
        if not entity_id:
            return Price()
        currency = self._hass.config.currency
        readable = True

        def convert(value: float | None, unit: str | None) -> float | None:
            nonlocal readable
            if value is None:
                return None
            price = price_per_unit(value, unit, currency, target, kwh_per_m3)
            readable = readable and price is not None
            return None if price is None else round(price, 6)

        state = self._hass.states.get(entity_id)
        present = None
        if state and state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            present = convert(
                parse_optional_float(state.state), state.attributes.get("unit_of_measurement")
            )
        mean = convert(*means[entity_id]) if entity_id in means else None
        return Price(
            value=present if mean is None else mean,
            now=present,
            is_average=mean is not None,
            unreadable=None if readable else entity_id,
        )

    async def async_read(
        self,
        config: Mapping[str, Any],
        bands: Sequence[Mapping[str, Any]],
        cycle: tuple[date, date],
        kwh_per_m3: float,
    ) -> Telemetry:
        """Read everything there is. What is missing stays empty."""
        now = dt_util.now()
        sources = await async_get_energy_sources(self._hass)
        used = meters(config, sources)
        statistics: dict[str, Any] = {}
        try:
            statistics = await self._async_statistics(
                config, bands, cycle, kwh_per_m3, sources, used, now
            )
        except Exception:
            _LOGGER.warning("Cannot read the energy statistics", exc_info=True)
        means = statistics.pop("means", {})
        power = self._price(config[CONF_MARKET_PRICE_ENTITY], means)
        gas = self._price(
            config[CONF_GAS_MARKET_PRICE_ENTITY], means, config[CONF_GAS_UNIT], kwh_per_m3
        )
        by_band = {
            band[CONF_NAME]: self._price(band.get(CONF_MARKET_PRICE_ENTITY), means)
            for band in bands
        }
        known = [price for price in (power, *by_band.values()) if price.value is not None]
        return Telemetry(
            market_price=power.value,
            market_price_now=power.now,
            market_price_is_average=all(price.is_average for price in known),
            gas_market_price=gas.value,
            gas_market_price_is_average=gas.value is None or gas.is_average,
            unreadable_prices=[
                price.unreadable for price in (power, gas, *by_band.values()) if price.unreadable
            ],
            band_market_prices={
                name: price.value for name, price in by_band.items() if price.value is not None
            },
            band_contract_prices={
                band[CONF_NAME]: float(band[CONF_PRICE])
                for band in bands
                if band.get(CONF_PRICE) is not None
            },
            current_band=current_band(bands, now),
            heating=await async_read_heating(self._hass, config),
            **statistics,
        )

    async def _async_statistics(
        self,
        config: Mapping[str, Any],
        bands: Sequence[Mapping[str, Any]],
        cycle: tuple[date, date],
        kwh_per_m3: float,
        sources: EnergySources,
        used: Mapping[str, list[str]],
        now: datetime,
    ) -> dict[str, Any]:
        zone = dt_util.get_default_time_zone()
        start = datetime.combine(cycle[0], time.min, tzinfo=zone)
        end = min(now, datetime.combine(cycle[1] + timedelta(days=1), time.min, tzinfo=zone))
        in_cycle = await self._async_changes(start, end, {*used["import"], *used["gas"]}, "day")
        factors = await self._async_gas_factors(used["gas"], config[CONF_GAS_UNIT], kwh_per_m3)
        electricity = _merge(in_cycle, used["import"])
        gas = [
            sum(in_cycle[statistic].values()) * factors.get(statistic, 1.0)
            for statistic in used["gas"]
            if statistic in in_cycle
        ]

        shiftable = set(config[CONF_SHIFTABLE_DEVICES])
        prices = {
            entity_id
            for entity_id in (
                config[CONF_MARKET_PRICE_ENTITY],
                config[CONF_GAS_MARKET_PRICE_ENTITY],
                *(band.get(CONF_MARKET_PRICE_ENTITY) for band in bands),
            )
            if entity_id
        }
        key = (used, sources.devices, bands, shiftable, prices)
        if self._cache is None or self._cache[1] != key or now - self._cache[0] > CACHE_TIME:
            slow = await self._async_long_statistics(bands, sources, used, shiftable, now)
            slow["means"] = await self._async_mean_prices(prices, now)
            self._cache = (now, key, slow)
        return {
            "meter_kwh": round(sum(electricity.values()), 2) if electricity else None,
            "meter_gas": round(sum(gas), 2) if gas else None,
            **self._cache[2],
        }

    async def _async_long_statistics(
        self,
        bands: Sequence[Mapping[str, Any]],
        sources: EnergySources,
        used: Mapping[str, list[str]],
        shiftable: set[str],
        now: datetime,
    ) -> dict[str, Any]:
        """Return the last 12 months, and an average day of the last 90 days."""
        month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        first = datetime.combine(add_months(month.date(), -12), time.min, tzinfo=month.tzinfo)
        electric = [name for name in used if name != "gas"]
        monthly = await self._async_changes(
            first,
            now,
            {s for name in electric for s in used[name]} | {d["id"] for d in sources.devices},
            "month",
        )
        # The month in progress counts only until there is a complete one.
        complete = {start for rows in monthly.values() for start in rows if start < month}
        months = complete or {start for rows in monthly.values() for start in rows}

        def year(statistics: Iterable[str]) -> dict[datetime, float]:
            return {s: v for s, v in _merge(monthly, statistics).items() if s in months}

        def total(name: str) -> float | None:
            rows = year(used[name])
            return round(sum(rows.values()), 1) if rows else None

        devices = [
            {**device, "kwh": round(sum(year([device["id"]]).values()), 1)}
            for device in sources.devices
        ]
        return {
            "solar_kwh": total("solar"),
            "exported_kwh": total("export"),
            "imported_kwh": total("import"),
            "battery_charged_kwh": total("battery_in"),
            "battery_discharged_kwh": total("battery_out"),
            "months_covered": len(months),
            "monthly_solar": {s.month: round(v, 1) for s, v in year(used["solar"]).items()},
            "monthly_export": {s.month: round(v, 1) for s, v in year(used["export"]).items()},
            "devices": sorted(
                (
                    {**device, "shiftable": device["id"] in shiftable}
                    for device in devices
                    if device["kwh"] > MIN_DEVICE_KWH
                ),
                key=lambda device: -device["kwh"],
            ),
            **await self._async_usual_day(bands, used, now),
        }

    async def _async_usual_day(
        self, bands: Sequence[Mapping[str, Any]], used: Mapping[str, list[str]], now: datetime
    ) -> dict[str, Any]:
        names = [name for name in used if name != "gas"]
        hourly = await self._async_changes(
            now - timedelta(days=HOURLY_DAYS), now, {s for n in names for s in used[n]}, "hour"
        )
        rows = {name: _merge(hourly, used[name]) for name in names}
        if not rows["import"] and not rows["solar"]:
            return {}

        week = build_week(bands)
        band_kwh = {band[CONF_NAME]: 0.0 for band in bands}
        if week:
            for start, value in rows["import"].items():
                band_kwh[week[start.weekday()][start.hour]] += value

        def average(name: str, hour: int) -> float:
            values = [value for start, value in rows[name].items() if start.hour == hour]
            return sum(values) / len(values) if values else 0.0

        day = []
        for hour in range(24):
            flows = {name: average(name, hour) for name in names}
            house = (
                flows["import"]
                + flows["solar"]
                + flows["battery_out"]
                - flows["export"]
                - flows["battery_in"]
            )
            day.append(
                {
                    "hour": hour,
                    "band": week[0][hour] if week else None,
                    "imported_kwh": round(flows["import"], 3),
                    "exported_kwh": round(flows["export"], 3),
                    "solar_kwh": round(flows["solar"], 3),
                    "battery_kwh": round(flows["battery_out"], 3),
                    "house_kwh": round(max(0.0, house), 3),
                }
            )
        return {
            "band_kwh": {name: round(kwh, 1) for name, kwh in band_kwh.items()},
            "hourly": day,
        }
