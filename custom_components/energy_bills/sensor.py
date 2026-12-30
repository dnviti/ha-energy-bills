"""Sensors of Energy Bills."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import STATUSES
from .coordinator import EnergyBillsConfigEntry, EnergyBillsCoordinator
from .entity import EnergyBillsEntity
from .units import KWH

PARALLEL_UPDATES = 0

type Data = dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class EnergyBillsSensorDescription(SensorEntityDescription):
    """A sensor, its value and its attributes."""

    value: Callable[[Data], Any]
    attributes: Callable[[Data], Data] | None = None
    price_per: str | None = None  # "kWh" or "gas": the unit is currency per that


def _year(name: str) -> Callable[[Data], Any]:
    """Return a value of the last 12 months, unknown while there are no bills."""

    def value(data: Data) -> Any:
        year = data["analytics"]["rolling_12m"]
        return year[name] if year["months_covered"] else None

    return value


def _next(name: str) -> Callable[[Data], Any]:
    return lambda data: data["analytics"]["next_bill"][name]


def _latest_attributes(data: Data) -> Data:
    bill = data["analytics"]["latest_bill"] or {}
    electricity, gas = bill.get("electricity") or {}, bill.get("gas") or {}
    return {
        "invoice_number": bill.get("invoice_number"),
        "supplier": bill.get("supplier"),
        "period_start": bill.get("period_start"),
        "period_end": bill.get("period_end"),
        "issue_date": bill.get("issue_date"),
        "due_date": bill.get("due_date"),
        "electricity_cost": electricity.get("total"),
        "electricity_kwh": electricity.get("kwh"),
        "gas_cost": gas.get("total"),
        "gas_quantity": gas.get("quantity"),
        "gas_unit": data["analytics"]["gas_unit"],
        "fees": bill.get("fees_total"),
        "conditions_expire_on": data["analytics"]["contract"]["expiry_date"],
    }


def _year_attributes(data: Data) -> Data:
    year, contract = data["analytics"]["rolling_12m"], data["analytics"]["contract"]
    return {
        "period_start": year["period_start"],
        "period_end": year["period_end"],
        "months_covered": year["months_covered"],
        "monthly_average": year["monthly_average"],
        "fees": year["fees"],
        "bills": data["analytics"]["bills_count"],
        "conditions_expired": contract["expired"],
        "conditions_expire_on": contract["expiry_date"],
    }


def _next_attributes(data: Data) -> Data:
    bill = data["analytics"]["next_bill"]
    return {
        "period_start": bill["period_start"],
        "period_end": bill["period_end"],
        "estimated_kwh": bill["kwh"],
        "estimated_gas": bill["gas_quantity"],
        "metered_kwh": bill["meter_kwh"],
        "metered_gas": bill["meter_gas"],
        "days_elapsed": bill["days_elapsed"],
        "total_days": bill["total_days"],
        "fees": bill["fees"],
        "method": bill["method"],
        "uses_meters": bill["uses_meters"],
    }


def _annual_attributes(data: Data) -> Data:
    forecast, tariff = data["analytics"]["annual_forecast"], data["analytics"]["tariff"]
    return {
        "electricity_cost": forecast["electricity"],
        "gas_cost": forecast["gas"],
        "fees": forecast["fees"],
        "change": forecast["delta"],
        "change_percent": forecast["delta_percent"],
        "electricity_price": (tariff["electricity"] or {}).get("variable"),
        "gas_price": (tariff["gas"] or {}).get("variable"),
        "market_price": tariff["market"]["price"],
    }


def _solar_attributes(data: Data) -> Data:
    solar = data["analytics"]["solar_12m"]
    return {
        key: solar[key]
        for key in (
            "produced_kwh",
            "exported_kwh",
            "imported_kwh",
            "self_consumed_kwh",
            "self_consumption_percent",
            "months_covered",
        )
    }


def _status_attributes(data: Data) -> Data:
    answer = data["last_answer"] or {}
    return {
        "provider": data["provider_name"],
        "model": data["model"],
        "backup_model": data["backup_model"],
        "last_answer_from": answer.get("model"),
        "answered_by_backup": answer.get("from_backup"),
        "backup_reason": answer.get("backup_reason"),
        "last_read_at": data["last_read_at"],
        "last_file": data["last_read_file"],
        "last_error": data["last_error"] or None,
        "archived_pdfs": data["archived_pdfs"],
    }


def _money(
    key: str, value: Callable[[Data], Any], attributes: Callable[[Data], Data] | None = None
) -> EnergyBillsSensorDescription:
    return EnergyBillsSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value=value,
        attributes=attributes,
    )


SENSORS = (
    _money("total_cost_12m", _year("total"), _year_attributes),
    _money("electricity_cost_12m", _year("electricity")),
    _money("gas_cost_12m", _year("gas")),
    _money(
        "other_bills_12m",
        lambda data: (
            data["analytics"]["rolling_12m"]["other_services"]
            if data["analytics"]["bills_count"]
            else None
        ),
    ),
    _money(
        "latest_bill",
        lambda data: (data["analytics"]["latest_bill"] or {}).get("total"),
        _latest_attributes,
    ),
    EnergyBillsSensorDescription(
        key="electricity_price",
        translation_key="electricity_price",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        price_per=KWH,
        value=_year("electricity_price"),
    ),
    EnergyBillsSensorDescription(
        key="gas_price",
        translation_key="gas_price",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        price_per="gas",
        value=_year("gas_price"),
    ),
    EnergyBillsSensorDescription(
        key="electricity_12m",
        translation_key="electricity_12m",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=_year("kwh"),
    ),
    EnergyBillsSensorDescription(
        key="gas_12m",
        translation_key="gas_12m",
        suggested_display_precision=0,
        value=_year("gas_quantity"),
    ),
    _money("next_bill", _next("total"), _next_attributes),
    _money("next_bill_electricity", _next("electricity")),
    _money("next_bill_gas", _next("gas")),
    _money(
        "annual_forecast",
        lambda data: data["analytics"]["annual_forecast"]["total"],
        _annual_attributes,
    ),
    _money(
        "solar_savings_12m",
        lambda data: data["analytics"]["solar_12m"]["savings"],
        _solar_attributes,
    ),
    EnergyBillsSensorDescription(
        key="archived_bills",
        translation_key="archived_bills",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda data: data["analytics"]["bills_count"],
    ),
    EnergyBillsSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATUSES),
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda data: data["status"],
        attributes=_status_attributes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyBillsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(EnergyBillsSensor(entry.runtime_data, item) for item in SENSORS)


class EnergyBillsSensor(EnergyBillsEntity, SensorEntity):
    """One number of the bills device."""

    entity_description: EnergyBillsSensorDescription

    def __init__(
        self, coordinator: EnergyBillsCoordinator, description: EnergyBillsSensorDescription
    ) -> None:
        """Choose the units that depend on the home."""
        super().__init__(coordinator, description)
        currency = coordinator.hass.config.currency
        gas_unit = coordinator.data["analytics"]["gas_unit"]
        if description.device_class is SensorDeviceClass.MONETARY:
            self._attr_native_unit_of_measurement = currency
        elif description.price_per:
            per = gas_unit if description.price_per == "gas" else description.price_per
            self._attr_native_unit_of_measurement = f"{currency}/{per}"
        elif description.key == "gas_12m":
            is_kwh = gas_unit == KWH
            self._attr_device_class = SensorDeviceClass.ENERGY if is_kwh else SensorDeviceClass.GAS
            self._attr_native_unit_of_measurement = (
                UnitOfEnergy.KILO_WATT_HOUR if is_kwh else UnitOfVolume.CUBIC_METERS
            )

    @property
    def native_value(self) -> Any:
        """Return the number."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> Data:
        """Return the details, with the entry id by which the cards find their data."""
        attributes = self.entity_description.attributes
        return {
            "entry_id": self.coordinator.config_entry.entry_id,
            **(attributes(self.coordinator.data) if attributes else {}),
        }
