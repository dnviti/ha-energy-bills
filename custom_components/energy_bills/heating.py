"""Temperatures the home asks to its heating, from a thermostat and a schedule helper."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import time
from statistics import fmean
from typing import Any, Final

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    CONF_CLIMATE_ENTITY,
    CONF_COMFORT_TEMPERATURE,
    CONF_SCHEDULE_ENTITY,
    CONF_SETBACK_TEMPERATURE,
)
from .models import parse_optional_float
from .offers import schedule_metrics

DEFAULT_COMFORT_C: Final = 20.0
DEFAULT_SETBACK_C: Final = 17.0


def _clock(value: Any) -> str:
    if isinstance(value, time):
        # A block that ends at midnight is stored as the last instant of the day.
        return "24:00" if value == time.max else f"{value:%H:%M}"
    return str(value)[:5]


def day_slots(
    blocks: list[Mapping[str, Any]], comfort_c: float, setback_c: float, unit: str
) -> list[dict[str, Any]]:
    """Turn the blocks of a schedule into temperature changes along a day."""
    slots = [{"time": "00:00", "temperature": setback_c}]
    for block in sorted(blocks, key=lambda b: _clock(b["from"])):
        own = parse_optional_float((block.get("data") or {}).get("temperature"))
        warm = (
            comfort_c
            if own is None
            else TemperatureConverter.convert(own, unit, UnitOfTemperature.CELSIUS)
        )
        start, end = _clock(block["from"]), _clock(block["to"])
        if slots[-1]["time"] == start:
            slots.pop()
        slots.append({"time": start, "temperature": round(warm, 2)})
        if end < "24:00":
            slots.append({"time": end, "temperature": setback_c})
    return slots


async def async_read_heating(hass: HomeAssistant, config: Mapping[str, Any]) -> dict[str, Any]:
    """Return the usual day of the heating, with temperatures in °C."""
    unit = hass.config.units.temperature_unit

    def celsius(value: Any) -> float | None:
        number = parse_optional_float(value)
        if number is None:
            return None
        return round(TemperatureConverter.convert(number, unit, UnitOfTemperature.CELSIUS), 2)

    result: dict[str, Any] = {
        "source": None,
        "target_c": None,
        "current_c": None,
        "slots": [],
        "average_c": None,
    }
    climate = hass.states.get(config[CONF_CLIMATE_ENTITY] or "")
    if climate and climate.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        limits = [
            number
            for key in ("target_temp_low", "target_temp_high")
            if (number := celsius(climate.attributes.get(key))) is not None
        ]
        target = celsius(climate.attributes.get("temperature"))
        if target is None and limits:
            target = fmean(limits)
        result |= {
            "target_c": target,
            "current_c": celsius(climate.attributes.get("current_temperature")),
        }
        if target is not None:
            result |= {
                "source": "climate",
                **schedule_metrics([{"time": "00:00", "temperature": target}]),
            }

    schedule = config[CONF_SCHEDULE_ENTITY]
    if not schedule or not hass.states.get(schedule):
        return result
    try:
        answer = await hass.services.async_call(
            "schedule",
            "get_schedule",
            {"entity_id": schedule},
            blocking=True,
            return_response=True,
        )
    except HomeAssistantError:
        return result
    week = (answer or {}).get(schedule)
    if not isinstance(week, Mapping):
        return result
    comfort = celsius(config[CONF_COMFORT_TEMPERATURE])
    setback = celsius(config[CONF_SETBACK_TEMPERATURE])
    days = [
        schedule_metrics(
            day_slots(
                list(blocks),
                DEFAULT_COMFORT_C if comfort is None else comfort,
                DEFAULT_SETBACK_C if setback is None else setback,
                unit,
            )
        )
        for blocks in week.values()
    ]
    if not days:
        return result
    usual, _ = Counter(
        tuple((slot["time"], slot["temperature"]) for slot in day["slots"]) for day in days
    ).most_common(1)[0]
    return result | {
        "source": "schedule",
        **schedule_metrics([{"time": t, "temperature": value} for t, value in usual]),
    }
