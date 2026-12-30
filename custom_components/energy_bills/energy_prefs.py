"""Meters and appliances the user already chose for the Energy dashboard."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.energy.data import async_get_manager
from homeassistant.core import HomeAssistant


@dataclass(frozen=True, slots=True, kw_only=True)
class EnergySources:
    """Statistic ids of the Energy dashboard."""

    grid_import: list[str] = field(default_factory=list)
    grid_export: list[str] = field(default_factory=list)
    solar: list[str] = field(default_factory=list)
    gas: list[str] = field(default_factory=list)
    home: list[str] = field(default_factory=list)  # meter of the whole home
    battery_in: list[str] = field(default_factory=list)
    battery_out: list[str] = field(default_factory=list)
    devices: list[dict[str, Any]] = field(default_factory=list)  # id, name, included_in


def _name(hass: HomeAssistant, statistic_id: str, name: str | None) -> str:
    if name:
        return name
    if state := hass.states.get(statistic_id):
        return state.name
    return statistic_id.replace(":", ".").split(".")[-1].replace("_", " ").capitalize()


async def async_get_energy_sources(hass: HomeAssistant) -> EnergySources:
    """Read the preferences of the Energy dashboard, empty when it is not set up."""
    if "energy" not in hass.config.components:
        return EnergySources()
    preferences = (await async_get_manager(hass)).data or {}
    sources = EnergySources()
    for source in preferences.get("energy_sources", []):
        for statistics, keys in {
            "grid": (
                (sources.grid_import, ("stat_energy_from",)),
                (sources.grid_export, ("stat_energy_to",)),
            ),
            "solar": ((sources.solar, ("stat_energy_from",)),),
            "gas": ((sources.gas, ("stat_energy_from",)),),
            "home": ((sources.home, ("stat_energy_to",)),),
            # A battery has either the totals or one meter per direction.
            "battery": (
                (
                    sources.battery_out,
                    ("stat_energy_from", "stat_energy_to_home", "stat_energy_to_grid"),
                ),
                (
                    sources.battery_in,
                    ("stat_energy_to", "stat_energy_from_grid", "stat_energy_from_solar"),
                ),
            ),
        }.get(source["type"], ()):
            statistics.extend(source[key] for key in keys if source.get(key))
    for device in preferences.get("device_consumption", []):
        statistic = device["stat_consumption"]
        sources.devices.append(
            {
                "id": statistic,
                "name": _name(hass, statistic, device.get("name")),
                "included_in": device.get("included_in_stat"),
            }
        )
    return sources
