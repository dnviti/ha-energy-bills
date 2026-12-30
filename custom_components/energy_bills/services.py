"""Actions of Energy Bills."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import Unauthorized, UnknownUser
from homeassistant.helpers import config_validation as cv

from .access import may_change
from .const import DOMAIN, MAX_UPLOAD_BYTES
from .coordinator import EnergyBillsCoordinator
from .errors import BillsError

SERVICE_READ_BILL = "read_bill"
SERVICE_REREAD_BILLS = "reread_bills"
SERVICE_UPDATE_FORECAST = "update_forecast"
SERVICE_DELETE_BILL = "delete_bill"
ATTR_PATH = "path"
ATTR_BILL_ID = "bill_id"
ATTR_REPLACE = "replace"

_ENTRY = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}


async def _async_coordinator(call: ServiceCall) -> EnergyBillsCoordinator:
    """Return the chosen entry, or the only one, if the user may change it."""
    wanted = call.data.get(ATTR_CONFIG_ENTRY_ID)
    loaded = [
        entry
        for entry in call.hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and wanted in (None, entry.entry_id)
    ]
    if not loaded:
        raise BillsError("entry_not_loaded")
    if len(loaded) > 1:
        raise BillsError("entry_needed")
    if call.context.user_id:
        user = await call.hass.auth.async_get_user(call.context.user_id)
        if user is None:
            raise UnknownUser(context=call.context)
        if not may_change(call.hass, user, loaded[0]):
            raise Unauthorized(context=call.context)
    return loaded[0].runtime_data


def _read_file(hass: HomeAssistant, path: str) -> bytes:
    """Read a file in the executor: also the check of the path touches the disk."""
    if not hass.config.is_allowed_path(path):
        raise BillsError("path_not_allowed", path=path)
    if Path(path).stat().st_size > MAX_UPLOAD_BYTES:
        raise BillsError("file_too_big", megabytes=MAX_UPLOAD_BYTES // 1024**2)
    return Path(path).read_bytes()


async def _async_read_bill(call: ServiceCall) -> ServiceResponse:
    coordinator, path = await _async_coordinator(call), call.data[ATTR_PATH]
    try:
        pdf = await call.hass.async_add_executor_job(_read_file, call.hass, path)
    except OSError as err:
        raise BillsError("file_not_readable", path=path) from err
    bill, duplicate = await coordinator.async_read_bill(
        pdf, Path(path).name, replace=call.data[ATTR_REPLACE]
    )
    if duplicate:
        await coordinator.async_resolve(duplicate["token"], "discard")
        if len(duplicate["meters"]) > 1:
            raise BillsError("bill_of_which_meter")
        raise BillsError("bill_already_there", id=duplicate["existing"]["id"])
    return dict(bill)


async def _async_reread_bills(call: ServiceCall) -> None:
    await (await _async_coordinator(call)).async_reread_all()


async def _async_update_forecast(call: ServiceCall) -> None:
    await (await _async_coordinator(call)).async_refresh()


async def _async_delete_bill(call: ServiceCall) -> None:
    await (await _async_coordinator(call)).async_delete_bill(call.data[ATTR_BILL_ID])


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register the actions. Called once."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_READ_BILL,
        _async_read_bill,
        vol.Schema(
            {
                vol.Required(ATTR_PATH): cv.string,
                vol.Optional(ATTR_REPLACE, default=False): cv.boolean,
                **_ENTRY,
            }
        ),
        SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REREAD_BILLS, _async_reread_bills, vol.Schema(_ENTRY)
    )
    hass.services.async_register(
        DOMAIN, SERVICE_UPDATE_FORECAST, _async_update_forecast, vol.Schema(_ENTRY)
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DELETE_BILL,
        _async_delete_bill,
        vol.Schema({vol.Required(ATTR_BILL_ID): cv.string, **_ENTRY}),
    )
