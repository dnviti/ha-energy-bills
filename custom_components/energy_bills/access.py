"""Who may see and change the bills: whoever may do it with the entities of their device."""

from __future__ import annotations

from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


def _may(hass: HomeAssistant, user: User, entry: ConfigEntry, policy: str) -> bool:
    if user.is_admin:
        return True
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return bool(entities) and all(
        user.permissions.check_entity(entity.entity_id, policy) for entity in entities
    )


def may_read(hass: HomeAssistant, user: User, entry: ConfigEntry) -> bool:
    """Return True if the user can see every entity of the bills device."""
    return _may(hass, user, entry, POLICY_READ)


def may_change(hass: HomeAssistant, user: User, entry: ConfigEntry) -> bool:
    """Return True if the user can control every entity of the bills device."""
    return _may(hass, user, entry, POLICY_CONTROL)
