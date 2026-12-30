"""Buttons of Energy Bills."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import EnergyBillsConfigEntry, EnergyBillsCoordinator
from .entity import EnergyBillsEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EnergyBillsButtonDescription(ButtonEntityDescription):
    """A button and what it does."""

    press: Callable[[EnergyBillsCoordinator], Awaitable[Any]]


BUTTONS = (
    EnergyBillsButtonDescription(
        key="update_forecast",
        translation_key="update_forecast",
        press=lambda coordinator: coordinator.async_request_refresh(),
    ),
    EnergyBillsButtonDescription(
        key="reread_bills",
        translation_key="reread_bills",
        entity_category=EntityCategory.CONFIG,
        press=lambda coordinator: coordinator.async_reread_all(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyBillsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons."""
    async_add_entities(EnergyBillsButton(entry.runtime_data, item) for item in BUTTONS)


class EnergyBillsButton(EnergyBillsEntity, ButtonEntity):
    """A button of the bills device."""

    entity_description: EnergyBillsButtonDescription

    async def async_press(self) -> None:
        """Do it."""
        await self.entity_description.press(self.coordinator)
