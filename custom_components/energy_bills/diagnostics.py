"""Diagnostics without keys, suppliers and invoice numbers."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_BASE_URL
from .coordinator import EnergyBillsConfigEntry

TO_REDACT = {
    CONF_API_KEY,
    CONF_BASE_URL,
    "backup_reason",
    "filename",
    "id",
    "invoice_number",
    "last_error",
    "last_read_file",
    "notes",
    "offer_name",
    "replaced_bills",
    "supplier",
    "supply",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EnergyBillsConfigEntry
) -> dict[str, Any]:
    """Return settings and computed numbers."""
    data = {
        key: value
        for key, value in entry.runtime_data.data.items()
        if key not in ("title", "offers", "evaluations", "comparison")
    }
    return {
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": async_redact_data(dict(entry.options), TO_REDACT),
        "subentries": [
            {"type": item.subentry_type, "data": dict(item.data)}
            for item in entry.subentries.values()
        ],
        "summary": async_redact_data(data, TO_REDACT),
    }
