"""Forms of the solar planner: panels, batteries, rooms and settings."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlowResult,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CONF_ANNUAL_CONSUMPTION,
    CONF_AZIMUTH,
    CONF_CAPACITY,
    CONF_CAR_FUEL_PER_100KM,
    CONF_COOLING_KW,
    CONF_COST,
    CONF_COST_PER_BATTERY_KWH,
    CONF_COST_PER_HEAT_PUMP_KW,
    CONF_COST_PER_KWP,
    CONF_DISCOUNT_RATE,
    CONF_EFFICIENCY,
    CONF_ELECTRICITY_PRICE,
    CONF_EV_ENTITY,
    CONF_EV_KWH_PER_100KM,
    CONF_EXPORT_LIMIT_KW,
    CONF_EXPORT_PRICE,
    CONF_FIXED_COST,
    CONF_FUEL_HEATING_SHARE,
    CONF_FUEL_KWH_PER_UNIT,
    CONF_FUEL_PRICE,
    CONF_FUEL_UNIT,
    CONF_FUEL_YEARLY,
    CONF_HEATING_KW,
    CONF_HORIZON_YEARS,
    CONF_INVERTER_KW,
    CONF_KWP,
    CONF_LOSS,
    CONF_MANUAL_YIELDS,
    CONF_NAME,
    CONF_PLANNER,
    CONF_POWER,
    CONF_TAX_CREDIT_PERCENT,
    CONF_TAX_CREDIT_YEARS,
    CONF_TILT,
    DEFAULT_EFFICIENCY,
    DEFAULT_LOSS,
    DEFAULT_SETTINGS,
    DEFAULT_TILT,
    SUBENTRY_ARRAY,
    SUBENTRY_BATTERY,
    SUBENTRY_LOAD,
)
from .settings import parse_yields, saved_settings
from .sun_estimate import equator_azimuth


def _number(low: float, high: float, unit: str | None = None, step: float | str = "any") -> Any:
    config = selector.NumberSelectorConfig(
        min=low, max=high, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _money(hass: HomeAssistant, high: float, per: str = "") -> Any:
    return _number(0, high, f"{hass.config.currency}{per}")


class _PlannerSubentryFlow(ConfigSubentryFlow):
    """Add or change one item of the house."""

    def _schema(self) -> vol.Schema:
        raise NotImplementedError

    def _errors(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add an item."""
        errors = self._errors(user_input) if user_input else {}
        if user_input is not None and not errors:
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        return self._show("user", user_input, errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change an item."""
        subentry = self._get_reconfigure_subentry()
        errors = self._errors(user_input) if user_input else {}
        if user_input is not None and not errors:
            return self.async_update_and_abort(
                self._get_entry(), subentry, title=user_input[CONF_NAME], data=user_input
            )
        return self._show("reconfigure", user_input or subentry.data, errors)

    def _show(
        self, step_id: str, values: Mapping[str, Any] | None, errors: dict[str, str]
    ) -> SubentryFlowResult:
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(self._schema(), values),
            errors=errors,
        )


class ArraySubentryFlow(_PlannerSubentryFlow):
    """Solar panels that share tilt and direction."""

    def _schema(self) -> vol.Schema:
        facing = equator_azimuth(self.hass.config.latitude)
        return vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_KWP): _number(0.1, 1000, "kWp"),
                vol.Required(CONF_TILT, default=DEFAULT_TILT): vol.All(
                    _number(0, 90, "°", 1), vol.Coerce(int)
                ),
                vol.Required(CONF_AZIMUTH, default=facing): vol.All(
                    _number(0, 360, "°", 1), vol.Coerce(int)
                ),
                vol.Required(CONF_LOSS, default=DEFAULT_LOSS): _number(0, 60, "%"),
            }
        )


class BatterySubentryFlow(_PlannerSubentryFlow):
    """A home battery."""

    def _schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_CAPACITY): _number(0.1, 1000, "kWh"),
                vol.Required(CONF_POWER): _number(0.1, 500, "kW"),
                vol.Required(CONF_EFFICIENCY, default=DEFAULT_EFFICIENCY): _number(50, 100, "%"),
            }
        )


class LoadSubentryFlow(_PlannerSubentryFlow):
    """A room or zone that a heat pump could heat or cool."""

    def _schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_HEATING_KW, default=0): _number(0, 200, "kW"),
                vol.Required(CONF_COOLING_KW, default=0): _number(0, 200, "kW"),
                vol.Optional(CONF_COST): _money(self.hass, 10_000_000),
            }
        )

    def _errors(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        if user_input[CONF_HEATING_KW] or user_input[CONF_COOLING_KW]:
            return {}
        return {"base": "pv_load_empty"}


SUBENTRY_FLOWS: dict[str, type[ConfigSubentryFlow]] = {
    SUBENTRY_ARRAY: ArraySubentryFlow,
    SUBENTRY_BATTERY: BatterySubentryFlow,
    SUBENTRY_LOAD: LoadSubentryFlow,
}


def _planner_schema(hass: HomeAssistant, saved: Mapping[str, Any]) -> vol.Schema:
    """Group the settings; an empty field follows the bills or the default."""
    groups: dict[str, dict[str, Any]] = {
        "electricity": {
            CONF_ELECTRICITY_PRICE: _money(hass, 100_000, "/kWh"),
            CONF_EXPORT_PRICE: _money(hass, 100_000, "/kWh"),
            CONF_ANNUAL_CONSUMPTION: _number(100, 1_000_000, "kWh"),
            CONF_EV_ENTITY: selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="energy")
            ),
            CONF_INVERTER_KW: _number(0, 1000, "kW"),
            CONF_EXPORT_LIMIT_KW: _number(0, 1000, "kW"),
        },
        "heating": {
            CONF_FUEL_UNIT: selector.TextSelector(),
            CONF_FUEL_YEARLY: _number(0, 10_000_000),
            CONF_FUEL_PRICE: _money(hass, 1_000_000),
            CONF_FUEL_KWH_PER_UNIT: _number(0.01, 100_000, "kWh"),
            CONF_FUEL_HEATING_SHARE: _number(0, 100, "%"),
        },
        "costs": {
            CONF_COST_PER_KWP: _money(hass, 100_000_000, "/kWp"),
            CONF_COST_PER_BATTERY_KWH: _money(hass, 100_000_000, "/kWh"),
            CONF_COST_PER_HEAT_PUMP_KW: _money(hass, 100_000_000, "/kW"),
            CONF_FIXED_COST: _money(hass, 1_000_000_000),
            CONF_TAX_CREDIT_PERCENT: _number(0, 100, "%"),
            CONF_TAX_CREDIT_YEARS: vol.All(_number(1, 30, step=1), vol.Coerce(int)),
            CONF_DISCOUNT_RATE: _number(0, 30, "%"),
            CONF_HORIZON_YEARS: vol.All(_number(1, 40, step=1), vol.Coerce(int)),
        },
        "car": {
            CONF_EV_KWH_PER_100KM: _number(5, 100, "kWh"),
            CONF_CAR_FUEL_PER_100KM: _money(hass, 1_000_000),
        },
        "sun": {CONF_MANUAL_YIELDS: selector.TextSelector()},
    }
    return vol.Schema(
        {
            vol.Required(name): section(
                vol.Schema(
                    {
                        vol.Optional(
                            key,
                            description={
                                "suggested_value": saved.get(key, DEFAULT_SETTINGS.get(key))
                            },
                        ): value
                        for key, value in fields.items()
                    }
                ),
                {"collapsed": name not in ("electricity", "costs")},
            )
            for name, fields in groups.items()
        }
    )


class PlannerOptionsMixin:
    """Adds the step `pv_planner` to the options flow of the integration."""

    async def async_step_pv_planner(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set prices, costs and habits."""
        errors: dict[str, str] = {}
        saved = saved_settings(self.config_entry)
        if user_input is not None:
            saved = {key: value for group in user_input.values() for key, value in group.items()}
            try:
                parse_yields(saved.get(CONF_MANUAL_YIELDS) or "")
            except ValueError:
                errors["base"] = "pv_yields_invalid"
            else:
                return self.async_create_entry(
                    data={**self.config_entry.options, CONF_PLANNER: saved}
                )
        return self.async_show_form(
            step_id="pv_planner", data_schema=_planner_schema(self.hass, saved), errors=errors
        )
