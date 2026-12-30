"""What all the entities share."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EnergyBillsCoordinator


class EnergyBillsEntity(CoordinatorEntity[EnergyBillsCoordinator]):
    """An entity of the bills device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EnergyBillsCoordinator, description: EntityDescription) -> None:
        """Bind the entity to its entry."""
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Energy Bills",
            entry_type=DeviceEntryType.SERVICE,
        )
