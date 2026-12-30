"""Setup, options, new keys and the repeatable parts of Energy Bills."""

from __future__ import annotations

from collections.abc import Mapping
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback, valid_entity_id
from homeassistant.helpers import selector

from .ai_client import build_client
from .const import (
    BACKUP_NONE,
    BILLING_CYCLE_AUTO,
    BILLING_CYCLES,
    CONF_AI_TASK_ENTITY,
    CONF_API_KEY,
    CONF_BACKUP_PROVIDER,
    CONF_BASE_URL,
    CONF_BILLING_CYCLE,
    CONF_CLIMATE_ENTITY,
    CONF_COMFORT_TEMPERATURE,
    CONF_ELECTRICITY_NETWORK,
    CONF_ELECTRICITY_NETWORK_MONTHLY,
    CONF_ELECTRICITY_VAT,
    CONF_GAS_MARKET_PRICE_ENTITY,
    CONF_GAS_METER_ENTITIES,
    CONF_GAS_NETWORK,
    CONF_GAS_NETWORK_MONTHLY,
    CONF_GAS_UNIT,
    CONF_GAS_VAT,
    CONF_GRID_EXPORT_ENTITIES,
    CONF_GRID_IMPORT_ENTITIES,
    CONF_GRID_LOSSES,
    CONF_MARKET_PRICE_ENTITY,
    CONF_MODEL,
    CONF_NAME,
    CONF_PROVIDER,
    CONF_PROVIDERS,
    CONF_SCHEDULE_ENTITY,
    CONF_SETBACK_TEMPERATURE,
    CONF_SHIFTABLE_DEVICES,
    CONF_SOLAR_PRODUCTION_ENTITIES,
    DOMAIN,
    METER_FIELDS,
    PROVIDER_AI_TASK,
    PROVIDER_GOOGLE,
    PROVIDER_MISTRAL,
    PROVIDER_OPENAI_COMPATIBLE,
    PROVIDERS,
    get_entry_config,
)
from .energy_prefs import EnergySources, async_get_energy_sources
from .pv.config_flow import SUBENTRY_FLOWS, PlannerOptionsMixin
from .subentries import TimeBandFlow, YearlyFeeFlow
from .units import CUBIC_METERS, GAS_UNITS, KWH

# Where gas bills are based on kWh.
KWH_GAS_COUNTRIES = frozenset(
    {"AT", "BE", "CH", "CZ", "DE", "DK", "ES", "FR", "GB", "IE", "LU", "SE", "SK"}
)

PRIVATE_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain")
EXAMPLE_URL = "http://192.0.2.10:11434/v1"

_KEY = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
_PRICE_ENTITY = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))


def _dropdown(options: list[str], key: str, *, multiple: bool = False) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            multiple=multiple,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _number(low: float, high: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low,
            max=high,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


# --- Who reads the bills --------------------------------------------------


def _choice_schema(config: Mapping[str, Any], *, name: str | None = None) -> vol.Schema:
    """Choose provider and backup."""
    fields: dict[Any, Any] = {}
    if name is not None:
        fields[vol.Required(CONF_NAME, default=name)] = selector.TextSelector()
    fields |= {
        vol.Required(CONF_PROVIDER, default=config.get(CONF_PROVIDER, PROVIDER_MISTRAL)): _dropdown(
            list(PROVIDERS), "provider"
        ),
        vol.Required(
            CONF_BACKUP_PROVIDER, default=config.get(CONF_BACKUP_PROVIDER, BACKUP_NONE)
        ): _dropdown([BACKUP_NONE, *PROVIDERS], "provider"),
    }
    return vol.Schema(fields)


def _provider_schema(provider_id: str, saved: Mapping[str, Any]) -> vol.Schema:
    """Ask the settings of one provider. A saved key is never shown."""
    provider = PROVIDERS[provider_id]
    if provider_id == PROVIDER_AI_TASK:
        return vol.Schema(
            {
                vol.Required(
                    CONF_AI_TASK_ENTITY,
                    description={"suggested_value": saved.get(CONF_AI_TASK_ENTITY)},
                ): selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task"))
            }
        )
    url = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL))
    if not provider.models:
        return vol.Schema(
            {
                vol.Required(
                    CONF_BASE_URL, description={"suggested_value": saved.get(CONF_BASE_URL)}
                ): url,
                vol.Required(
                    CONF_MODEL, description={"suggested_value": saved.get(CONF_MODEL)}
                ): selector.TextSelector(),
                vol.Optional(CONF_API_KEY): _KEY,
            }
        )
    return vol.Schema(
        {
            vol.Optional(CONF_API_KEY): _KEY,
            vol.Required(
                CONF_MODEL, default=saved.get(CONF_MODEL) or provider.models[0]
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(provider.models),
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(CONF_BASE_URL, default=saved.get(CONF_BASE_URL) or provider.base_url): url,
        }
    )


def _provider_settings(
    provider_id: str, saved: Mapping[str, Any], user_input: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the new settings: an empty key keeps the saved one, for the same server."""
    settings = {key: str(value).strip() for key, value in user_input.items()}
    if provider_id == PROVIDER_AI_TASK or settings.get(CONF_API_KEY):
        return settings
    before = saved.get(CONF_BASE_URL) or PROVIDERS[provider_id].base_url
    same = _host(settings[CONF_BASE_URL]) == _host(before)
    return {**settings, CONF_API_KEY: saved.get(CONF_API_KEY, "") if same else ""}


def _host(url: str) -> str | None:
    try:
        return urlsplit(url).hostname
    except ValueError:
        return None


def _is_private(host: str) -> bool:
    """Return True for an address that does not leave the home network."""
    try:
        return not ip_address(host).is_global
    except ValueError:
        name = host.lower().rstrip(".")
        return "." not in name or name.endswith(PRIVATE_SUFFIXES)


def _url_error(provider_id: str, url: str) -> str | None:
    """Check that a key goes only to its own service, and never in clear over the internet."""
    provider = PROVIDERS[provider_id]
    host = _host(url)
    if host is None or urlsplit(url).scheme not in ("http", "https"):
        return "invalid_url"
    if urlsplit(url).scheme == "http" and not _is_private(host):
        return "http_not_private"
    others = {_host(p.base_url) for p in PROVIDERS.values() if p.base_url and p is not provider}
    return "wrong_provider_url" if host in others else None


async def _async_check_provider(
    hass: HomeAssistant, provider_id: str, settings: Mapping[str, Any], *, key_optional: bool
) -> dict[str, str]:
    """Try the provider. Without a key there is nothing to try."""
    if (url := settings.get(CONF_BASE_URL)) is not None and (error := _url_error(provider_id, url)):
        return {CONF_BASE_URL: error}
    if key_optional and PROVIDERS[provider_id].key_required and not settings[CONF_API_KEY]:
        return {}
    client = build_client(
        hass, {CONF_PROVIDER: provider_id, CONF_PROVIDERS: {provider_id: settings}}
    )
    error = await client.async_validate()
    return {"base": error} if error else {}


def _provider_placeholders(provider_id: str) -> dict[str, str]:
    provider = PROVIDERS[provider_id]
    return {
        "provider": provider.name,
        "api_key_url": provider.api_key_url,
        "example_url": EXAMPLE_URL,
    }


# --- The home -------------------------------------------------------------


def _meters_schema(
    hass: HomeAssistant, config: Mapping[str, Any], sources: EnergySources | None
) -> vol.Schema:
    """Choose the meters. At first those of the Energy dashboard are suggested."""
    suggested = {key: config.get(key) or [] for key in METER_FIELDS}
    unit = config.get(CONF_GAS_UNIT)
    if sources:
        for key, statistics in (
            (CONF_GRID_IMPORT_ENTITIES, sources.grid_import),
            (CONF_GRID_EXPORT_ENTITIES, sources.grid_export),
            (CONF_SOLAR_PRODUCTION_ENTITIES, sources.solar),
            (CONF_GAS_METER_ENTITIES, sources.gas),
        ):
            # Statistics without an entity cannot be chosen here: they are followed anyway.
            if all(valid_entity_id(statistic) for statistic in statistics):
                suggested[key] = statistics
        unit = KWH if hass.config.country in KWH_GAS_COUNTRIES else CUBIC_METERS
    fields: dict[Any, Any] = {}
    for key in METER_FIELDS:
        classes = [SensorDeviceClass.ENERGY]
        if key == CONF_GAS_METER_ENTITIES:
            classes.append(SensorDeviceClass.GAS)
        fields[vol.Optional(key, description={"suggested_value": suggested[key]})] = (
            selector.EntitySelector(
                selector.EntitySelectorConfig(
                    domain="sensor", device_class=[str(c) for c in classes], multiple=True
                )
            )
        )
    fields[vol.Required(CONF_GAS_UNIT, default=unit or CUBIC_METERS)] = selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(GAS_UNITS), mode=selector.SelectSelectorMode.DROPDOWN
        )
    )
    return vol.Schema(fields)


def _suggest(config: Mapping[str, Any], key: str) -> vol.Optional:
    return vol.Optional(key, description={"suggested_value": config.get(key)})


def _tariff_schema(hass: HomeAssistant, config: Mapping[str, Any]) -> vol.Schema:
    percent = _number(0, 100, 0.1, "%")
    currency = hass.config.currency

    def money(per: str = "") -> selector.NumberSelector:
        return selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                step="any",
                unit_of_measurement=f"{currency}{per}",
                mode=selector.NumberSelectorMode.BOX,
            )
        )

    return vol.Schema(
        {
            vol.Required(CONF_BILLING_CYCLE, default=str(config[CONF_BILLING_CYCLE])): _dropdown(
                [BILLING_CYCLE_AUTO, *map(str, BILLING_CYCLES)], "billing_cycle"
            ),
            _suggest(config, CONF_MARKET_PRICE_ENTITY): _PRICE_ENTITY,
            _suggest(config, CONF_GAS_MARKET_PRICE_ENTITY): _PRICE_ENTITY,
            _suggest(config, CONF_ELECTRICITY_VAT): percent,
            _suggest(config, CONF_GAS_VAT): percent,
            _suggest(config, CONF_GRID_LOSSES): percent,
            _suggest(config, CONF_ELECTRICITY_NETWORK): money("/kWh"),
            _suggest(config, CONF_ELECTRICITY_NETWORK_MONTHLY): money(),
            _suggest(config, CONF_GAS_NETWORK): money(f"/{config[CONF_GAS_UNIT]}"),
            _suggest(config, CONF_GAS_NETWORK_MONTHLY): money(),
        }
    )


def _heating_schema(hass: HomeAssistant, config: Mapping[str, Any]) -> vol.Schema:
    unit = hass.config.units.temperature_unit
    temperature = _number(5, 30, 0.5, unit) if unit == "°C" else _number(40, 90, 1, unit)
    return vol.Schema(
        {
            _suggest(config, CONF_CLIMATE_ENTITY): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate")
            ),
            _suggest(config, CONF_SCHEDULE_ENTITY): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="schedule")
            ),
            _suggest(config, CONF_COMFORT_TEMPERATURE): temperature,
            _suggest(config, CONF_SETBACK_TEMPERATURE): temperature,
        }
    )


class EnergyBillsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Setup, reconfiguration and new keys."""

    VERSION = 1

    def __init__(self) -> None:
        """Start without answers."""
        self._title = ""
        self._data: dict[str, Any] = {CONF_PROVIDERS: {}}
        self._to_set_up: list[str] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EnergyBillsOptionsFlow:
        """Return the options of the home."""
        return EnergyBillsOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the parts of a home that can be repeated."""
        return {"time_band": TimeBandFlow, "yearly_fee": YearlyFeeFlow, **SUBENTRY_FLOWS}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose name, provider and backup."""
        return await self._async_choice("user", user_input, self.hass.config.location_name)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change provider or backup."""
        if user_input is None:
            data = self._get_reconfigure_entry().data
            self._data = {**data, CONF_PROVIDERS: dict(data[CONF_PROVIDERS])}
        return await self._async_choice("reconfigure", user_input, None)

    async def _async_choice(
        self, step_id: str, user_input: dict[str, Any] | None, name: str | None
    ) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            main, backup = user_input[CONF_PROVIDER], user_input[CONF_BACKUP_PROVIDER]
            if main != backup:
                self._title = user_input.get(CONF_NAME, "")
                self._data |= {CONF_PROVIDER: main, CONF_BACKUP_PROVIDER: backup}
                self._to_set_up = [main] if backup == BACKUP_NONE else [main, backup]
                return await self._async_next_provider()
            errors[CONF_BACKUP_PROVIDER] = "same_provider"
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                _choice_schema(self._data, name=name), user_input
            ),
            errors=errors,
        )

    async def _async_next_provider(self) -> ConfigFlowResult:
        """Ask the settings of main provider and backup, then go on."""
        if self._to_set_up:
            return await self._async_provider(self._to_set_up[0], None)
        if self.source != SOURCE_RECONFIGURE:
            return await self.async_step_meters()
        return self._async_save(self._get_reconfigure_entry(), "reconfigure_successful")

    async def _async_provider(
        self, provider_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        saved = self._data[CONF_PROVIDERS].get(provider_id, {})
        errors: dict[str, str] = {}
        if user_input is not None:
            settings = _provider_settings(provider_id, saved, user_input)
            # The first key can wait: bills can be read later.
            waiting = self.source != SOURCE_RECONFIGURE and provider_id == self._data[CONF_PROVIDER]
            errors = await _async_check_provider(
                self.hass, provider_id, settings, key_optional=waiting
            )
            if not errors:
                self._data[CONF_PROVIDERS] = {**self._data[CONF_PROVIDERS], provider_id: settings}
                self._to_set_up.pop(0)
                return await self._async_next_provider()
            user_input = {k: v for k, v in user_input.items() if k != CONF_API_KEY}
        return self.async_show_form(
            step_id=provider_id,
            data_schema=self.add_suggested_values_to_schema(
                _provider_schema(provider_id, saved), user_input
            ),
            errors=errors,
            description_placeholders=_provider_placeholders(provider_id),
        )

    async def async_step_mistral(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up Mistral."""
        return await self._async_provider(PROVIDER_MISTRAL, user_input)

    async def async_step_google(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Set up Google Gemini."""
        return await self._async_provider(PROVIDER_GOOGLE, user_input)

    async def async_step_openai_compatible(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up a server chosen by the user, also at home."""
        return await self._async_provider(PROVIDER_OPENAI_COMPATIBLE, user_input)

    async def async_step_ai_task(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up an AI Task entity."""
        return await self._async_provider(PROVIDER_AI_TASK, user_input)

    async def async_step_meters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the meters and finish."""
        if user_input is not None:
            return self.async_create_entry(title=self._title, data=self._data, options=user_input)
        sources = await async_get_energy_sources(self.hass)
        return self.async_show_form(
            step_id="meters", data_schema=_meters_schema(self.hass, {}, sources), last_step=True
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Ask for the key of the provider that rejected it."""
        self._to_set_up = [entry_data[CONF_PROVIDER]]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check and save the new key."""
        entry, provider_id = self._get_reauth_entry(), self._to_set_up[0]
        errors: dict[str, str] = {}
        if user_input is not None:
            providers = entry.data[CONF_PROVIDERS]
            settings = {
                **providers.get(provider_id, {}),
                CONF_API_KEY: user_input[CONF_API_KEY].strip(),
            }
            errors = await _async_check_provider(
                self.hass, provider_id, settings, key_optional=False
            )
            if not errors:
                self._data = {**entry.data, CONF_PROVIDERS: {**providers, provider_id: settings}}
                return self._async_save(entry, "reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _KEY}),
            errors=errors,
            description_placeholders=_provider_placeholders(provider_id),
        )

    @callback
    def _async_save(self, entry: ConfigEntry, reason: str) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(entry, data=self._data)
        # A loaded entry reloads itself through its update listener.
        if not entry.update_listeners:
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_abort(reason=reason)


class EnergyBillsOptionsFlow(PlannerOptionsMixin, OptionsFlow):
    """Settings of the home, a page for each subject."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose what to change."""
        pages = ["meters", "tariff", "heating"]
        if (await async_get_energy_sources(self.hass)).devices:
            pages.append("appliances")
        return self.async_show_menu(step_id="init", menu_options=[*pages, "pv_planner"])

    def _page(
        self, step_id: str, schema: vol.Schema, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Show a page, or save it: a field left empty is forgotten."""
        if user_input is None:
            return self.async_show_form(step_id=step_id, data_schema=schema, last_step=True)
        others = {k: v for k, v in self.config_entry.options.items() if k not in schema.schema}
        return self.async_create_entry(data={**others, **user_input})

    async def async_step_meters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the meters."""
        config = get_entry_config(self.config_entry)
        return self._page("meters", _meters_schema(self.hass, config, None), user_input)

    async def async_step_tariff(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Set billing cycle, taxes and market prices."""
        config = get_entry_config(self.config_entry)
        return self._page("tariff", _tariff_schema(self.hass, config), user_input)

    async def async_step_heating(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose thermostat and schedule."""
        config = get_entry_config(self.config_entry)
        return self._page("heating", _heating_schema(self.hass, config), user_input)

    async def async_step_appliances(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the appliances that can run when it is convenient."""
        devices = (await async_get_energy_sources(self.hass)).devices
        known = {device["id"] for device in devices}
        chosen = get_entry_config(self.config_entry)[CONF_SHIFTABLE_DEVICES]
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SHIFTABLE_DEVICES,
                    description={"suggested_value": [d for d in chosen if d in known]},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value=device["id"], label=device["name"])
                            for device in devices
                        ],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self._page("appliances", schema, user_input)
