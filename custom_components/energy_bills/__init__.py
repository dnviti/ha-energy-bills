"""Energy Bills: utility bills read by a language model, with forecasts and offers."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import EnergyBillsConfigEntry, EnergyBillsCoordinator
from .frontend import async_register_cards, async_serve_cards, async_unregister_cards
from .pv import async_remove_planner, async_setup_planner
from .services import async_register_services
from .store import BillStorage
from .views import async_register_views

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what all the entries share."""
    async_register_views(hass)
    async_register_services(hass)
    await async_serve_cards(hass)
    async_setup_planner(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EnergyBillsConfigEntry) -> bool:
    """Load bills, meters and entities."""
    coordinator = EnergyBillsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    async def started(hass: HomeAssistant) -> None:
        """Meters and dashboards may be ready only now."""
        await async_register_cards(hass)
        if coordinator.last_update_success and not was_running:
            await coordinator.async_refresh()

    was_running = hass.is_running
    entry.async_on_unload(async_at_started(hass, started))

    @callback
    def changed(event: Event[EventStateChangedData]) -> None:
        if hass.is_running:
            entry.async_create_task(hass, coordinator.async_request_refresh())

    if watched := coordinator.watched_entities:
        entry.async_on_unload(async_track_state_change_event(hass, watched, changed))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: EnergyBillsConfigEntry) -> None:
    """Apply new settings."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EnergyBillsConfigEntry) -> bool:
    """Unload the entities, and stop what is still reading or writing."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_close()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: EnergyBillsConfigEntry) -> None:
    """Delete bills and PDFs of the entry, and the cards with the last one."""
    await BillStorage(hass, entry.entry_id).async_remove()
    if not hass.config_entries.async_entries(DOMAIN):
        await async_unregister_cards(hass)
        await async_remove_planner(hass)
