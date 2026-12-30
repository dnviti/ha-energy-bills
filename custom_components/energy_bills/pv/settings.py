"""Prices, costs and habits of the solar planner."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_COST_PER_KWP,
    CONF_ELECTRICITY_PRICE,
    CONF_FUEL_KWH_PER_UNIT,
    CONF_FUEL_PRICE,
    CONF_FUEL_UNIT,
    CONF_FUEL_YEARLY,
    CONF_MANUAL_YIELDS,
    CONF_PLANNER,
    DEFAULT_MONEY,
    DEFAULT_SETTINGS,
    MONEY_KEYS,
)

# A good boiler turns this part of the fuel into heat.
BOILER_EFFICIENCY = 0.9


def parse_yields(text: str) -> list[float] | None:
    """Read twelve monthly yields separated by spaces, semicolons or commas."""
    if not (text := text.strip()):
        return None
    # In "1,5; 2,5" the comma is the decimal mark, in "1, 2" it separates.
    parts = text.replace(",", ".").split(";") if ";" in text else text.replace(",", " ").split()
    values = [float(part) for part in parts if part.strip()]
    if len(values) != 12 or not all(0 <= value <= 400 for value in values) or not sum(values):
        raise ValueError("twelve numbers between 0 and 400 are needed")
    return values


def saved_settings(entry: ConfigEntry) -> Mapping[str, Any]:
    """Return only what the person typed."""
    return entry.options.get(CONF_PLANNER, {})


def default_settings(hass: HomeAssistant) -> dict[str, Any]:
    """Return the starting values for the country's currency."""
    money = DEFAULT_MONEY.get(hass.config.currency, (0.0,) * len(MONEY_KEYS))
    return {**DEFAULT_SETTINGS, **dict(zip(MONEY_KEYS, money, strict=True))}


def bills_data(entry: ConfigEntry) -> dict[str, Any]:
    """Return prices and gas consumption found in the bills, if there are any."""
    runtime = getattr(entry, "runtime_data", None)
    return runtime.planner_data() if hasattr(runtime, "planner_data") else {}


def effective_settings(
    hass: HomeAssistant, entry: ConfigEntry, bills: Mapping[str, Any]
) -> dict[str, Any]:
    """Combine typed values, bills and defaults, in this order."""
    prices = bills.get("prices") or []
    gas_price = next((price["gas"] for price in prices if price["gas"]), 0.0)
    electricity_price = next((p["electricity"] for p in prices if p["electricity"]), None)
    gas_kwh = bills.get("gas_kwh_per_unit") or 10.0
    settings = default_settings(hass) | {
        CONF_FUEL_YEARLY: bills.get("gas_12m") or 0.0,
        CONF_FUEL_PRICE: gas_price,
        CONF_FUEL_UNIT: bills.get("gas_unit") or "m³",
        CONF_FUEL_KWH_PER_UNIT: round(gas_kwh * BOILER_EFFICIENCY, 2),
    }
    if electricity_price:
        settings[CONF_ELECTRICITY_PRICE] = electricity_price
    settings |= {key: value for key, value in saved_settings(entry).items() if value is not None}
    settings["costs_missing"] = not (
        settings[CONF_COST_PER_KWP] and settings[CONF_ELECTRICITY_PRICE]
    )
    return settings


def manual_yields(settings: Mapping[str, Any]) -> list[float] | None:
    """Return the yields typed by hand, already checked by the form."""
    return parse_yields(settings.get(CONF_MANUAL_YIELDS) or "")
