"""Data of the solar planner card. The simulation itself runs in the card."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey

from ..access import may_read
from ..const import DOMAIN, get_entry_config
from .const import (
    CONF_AZIMUTH,
    CONF_EV_ENTITY,
    CONF_MANUAL_YIELDS,
    CONF_TILT,
    DEFAULT_TILT,
    SUBENTRY_ARRAY,
    SUBENTRY_BATTERY,
    SUBENTRY_LOAD,
)
from .settings import bills_data, effective_settings, manual_yields
from .sun_estimate import equator_azimuth
from .sun_store import SunStore
from .usage import async_find_sources, async_read_usage

DATA_SUN: HassKey[SunStore] = HassKey(f"{DOMAIN}_pv_sun")


def _plane_key(tilt: int, azimuth: int) -> str:
    return f"{tilt}/{azimuth % 360}"


def _find_entry(hass: HomeAssistant, entry_id: str | None) -> ConfigEntry | None:
    """Return the entry asked for, or the first one."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if entry_id is None:
        return entries[0] if entries else None
    return next((entry for entry in entries if entry.entry_id == entry_id), None)


def _items(entry: ConfigEntry, kind: str) -> list[dict[str, Any]]:
    return [
        {"id": subentry.subentry_id, **subentry.data}
        for subentry in entry.subentries.values()
        if subentry.subentry_type == kind
    ]


def _plane(sun: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in sun.items() if key not in ("temperature", "fetched")}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/pv/data", vol.Optional("entry_id"): str}
)
@websocket_api.async_response
async def ws_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send what the card needs to simulate a year."""
    if (entry := _find_entry(hass, msg.get("entry_id"))) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No loaded entry")
        return
    if not may_read(hass, connection.user, entry):
        connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Not allowed")
        return
    bills = bills_data(entry)
    settings = effective_settings(hass, entry, bills)
    sources = await async_find_sources(hass, get_entry_config(entry), settings)
    usage = await async_read_usage(hass, sources, settings)

    arrays = _items(entry, SUBENTRY_ARRAY)
    batteries = _items(entry, SUBENTRY_BATTERY)
    yields = manual_yields(settings)
    reference = (DEFAULT_TILT, equator_azimuth(hass.config.latitude))
    store = hass.data[DATA_SUN]
    planes: dict[str, dict[str, Any]] = {}
    temperature: list[float] = []
    for tilt, azimuth in (reference, *((a[CONF_TILT], a[CONF_AZIMUTH]) for a in arrays)):
        if (key := _plane_key(tilt, azimuth)) not in planes:
            sun = await store.async_get(tilt, azimuth, yields)
            planes[key] = _plane(sun)
            temperature = temperature or sun["temperature"]

    missing = []
    if not sources.load:
        missing.append("consumption_sensor")
    elif not usage["measured_days"]:
        missing.append("consumption_history")
    if sources.solar and not arrays:
        missing.append("arrays")
    if (sources.battery_in or sources.battery_out) and not batteries:
        missing.append("batteries")
    if settings["costs_missing"]:
        missing.append("costs")

    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "currency": hass.config.currency,
            "settings": {
                key: value
                for key, value in settings.items()
                if key not in (CONF_EV_ENTITY, CONF_MANUAL_YIELDS, "costs_missing")
            },
            "prices": bills.get("prices") or [],
            "arrays": arrays,
            "batteries": batteries,
            "loads": _items(entry, SUBENTRY_LOAD),
            "usage": usage,
            "reference": {"tilt": reference[0], "azimuth": reference[1]},
            "planes": planes,
            "temperature": temperature,
            "missing": missing,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/pv/plane",
        vol.Optional("entry_id"): str,
        vol.Required("tilt"): vol.All(int, vol.Range(min=0, max=90)),
        vol.Required("azimuth"): vol.All(int, vol.Range(min=0, max=360)),
    }
)
@websocket_api.async_response
async def ws_plane(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the production of 1 kWp on a plane the person is trying."""
    if (entry := _find_entry(hass, msg.get("entry_id"))) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No loaded entry")
        return
    if not may_read(hass, connection.user, entry):
        connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Not allowed")
        return
    yields = manual_yields(effective_settings(hass, entry, {}))
    sun = await hass.data[DATA_SUN].async_get(msg["tilt"], msg["azimuth"], yields)
    connection.send_result(
        msg["id"], {"key": _plane_key(msg["tilt"], msg["azimuth"]), **_plane(sun)}
    )


@callback
def async_setup_planner(hass: HomeAssistant) -> None:
    """Register the commands of the card, once."""
    if DATA_SUN in hass.data:
        return
    hass.data[DATA_SUN] = SunStore(hass)
    websocket_api.async_register_command(hass, ws_data)
    websocket_api.async_register_command(hass, ws_plane)


async def async_remove_planner(hass: HomeAssistant) -> None:
    """Delete the saved sunshine, with the last entry of the integration."""
    await (hass.data.get(DATA_SUN) or SunStore(hass)).async_remove()
