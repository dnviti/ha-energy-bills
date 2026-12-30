"""Time-of-use bands and yearly fees: as many as the contract has."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.helpers import selector
from homeassistant.helpers.translation import async_get_translations

from .const import (
    CONF_AMOUNT,
    CONF_DAYS,
    CONF_END,
    CONF_MARKET_PRICE_ENTITY,
    CONF_MONTHS,
    CONF_NAME,
    CONF_PERIODS,
    CONF_PRICE,
    CONF_START,
    DOMAIN,
    WEEKDAYS,
)


class _NamedPartFlow(ConfigSubentryFlow):
    """Add or change a part of the contract that has its own name."""

    async def _async_schema(self) -> vol.Schema:
        raise NotImplementedError

    def _check(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add."""
        return await self._async_edit("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change."""
        return await self._async_edit("reconfigure", user_input)

    async def _async_edit(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        entry = self._get_entry()
        changing = self.source == SOURCE_RECONFIGURE
        current = self._get_reconfigure_subentry() if changing else None
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME] = user_input[CONF_NAME].strip()
            if any(
                item.title.casefold() == name.casefold() and item is not current
                for item in entry.subentries.values()
                if item.subentry_type == self._subentry_type
            ):
                errors[CONF_NAME] = "name_in_use"
            errors = errors or self._check(user_input)
            if not errors and current:
                return self.async_update_and_abort(entry, current, title=name, data=user_input)
            if not errors:
                return self.async_create_entry(title=name, data=user_input)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                await self._async_schema(), user_input or (current.data if current else None)
            ),
            errors=errors,
        )


class TimeBandFlow(_NamedPartFlow):
    """A band of the tariff, for example Peak or Night."""

    async def _async_schema(self) -> vol.Schema:
        currency = self.hass.config.currency
        time = selector.TimeSelector()
        # The frontend does not translate the options of a selector inside another one.
        texts = await async_get_translations(
            self.hass, self.hass.config.language, "selector", [DOMAIN]
        )
        days = [
            selector.SelectOptionDict(
                value=day,
                label=texts.get(f"component.{DOMAIN}.selector.weekday.options.{day}", day),
            )
            for day in WEEKDAYS
        ]
        return vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Optional(CONF_PERIODS): selector.ObjectSelector(
                    selector.ObjectSelectorConfig(
                        multiple=True,
                        translation_key="period",
                        label_field=CONF_START,
                        description_field=CONF_END,
                        fields={
                            CONF_DAYS: selector.ObjectSelectorField(
                                selector=selector.SelectSelector(
                                    selector.SelectSelectorConfig(
                                        options=days,
                                        multiple=True,
                                        mode=selector.SelectSelectorMode.LIST,
                                    )
                                )
                            ),
                            CONF_START: selector.ObjectSelectorField(selector=time, required=True),
                            CONF_END: selector.ObjectSelectorField(selector=time, required=True),
                        },
                    )
                ),
                vol.Optional(CONF_PRICE): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        step="any",
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement=f"{currency}/kWh",
                    )
                ),
                vol.Optional(CONF_MARKET_PRICE_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
            }
        )

    def _check(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        if any(p[CONF_START] == p[CONF_END] for p in user_input.get(CONF_PERIODS) or ()):
            return {CONF_PERIODS: "period_empty"}
        return {}


class YearlyFeeFlow(_NamedPartFlow):
    """A fee collected with the bills, for example a broadcasting licence."""

    async def _async_schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_AMOUNT): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        step="any",
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement=self.hass.config.currency,
                    )
                ),
                vol.Optional(CONF_MONTHS): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[str(month) for month in range(1, 13)],
                        multiple=True,
                        translation_key="month",
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
