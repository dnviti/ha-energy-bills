"""Constants of Energy Bills."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

DOMAIN: Final = "energy_bills"

# Entry data: who reads the bills.
CONF_PROVIDER: Final = "provider"
CONF_BACKUP_PROVIDER: Final = "backup_provider"
CONF_PROVIDERS: Final = "providers"
CONF_API_KEY: Final = "api_key"
CONF_BASE_URL: Final = "base_url"
CONF_MODEL: Final = "model"
CONF_AI_TASK_ENTITY: Final = "ai_task_entity"
BACKUP_NONE: Final = "none"

# Entry options: the home.
CONF_GRID_IMPORT_ENTITIES: Final = "grid_import_entities"
CONF_GRID_EXPORT_ENTITIES: Final = "grid_export_entities"
CONF_SOLAR_PRODUCTION_ENTITIES: Final = "solar_production_entities"
CONF_GAS_METER_ENTITIES: Final = "gas_meter_entities"
CONF_MARKET_PRICE_ENTITY: Final = "market_price_entity"
CONF_GAS_MARKET_PRICE_ENTITY: Final = "gas_market_price_entity"
CONF_GAS_UNIT: Final = "gas_unit"
CONF_BILLING_CYCLE: Final = "billing_cycle"
CONF_ELECTRICITY_VAT: Final = "electricity_vat"
CONF_GAS_VAT: Final = "gas_vat"
CONF_GRID_LOSSES: Final = "grid_losses"
# Network charges and levies, before VAT: per unit and per month.
CONF_ELECTRICITY_NETWORK: Final = "electricity_network"
CONF_ELECTRICITY_NETWORK_MONTHLY: Final = "electricity_network_monthly"
CONF_GAS_NETWORK: Final = "gas_network"
CONF_GAS_NETWORK_MONTHLY: Final = "gas_network_monthly"
CONF_CLIMATE_ENTITY: Final = "climate_entity"
CONF_SCHEDULE_ENTITY: Final = "schedule_entity"
CONF_COMFORT_TEMPERATURE: Final = "comfort_temperature"
CONF_SETBACK_TEMPERATURE: Final = "setback_temperature"
CONF_SHIFTABLE_DEVICES: Final = "shiftable_devices"

METER_FIELDS: Final = (
    CONF_GRID_IMPORT_ENTITIES,
    CONF_GRID_EXPORT_ENTITIES,
    CONF_SOLAR_PRODUCTION_ENTITIES,
    CONF_GAS_METER_ENTITIES,
)

BILLING_CYCLE_AUTO: Final = "auto"
BILLING_CYCLES: Final = (1, 2, 3, 4, 6, 12)

# Subentries.
SUBENTRY_TIME_BAND: Final = "time_band"
SUBENTRY_YEARLY_FEE: Final = "yearly_fee"
CONF_NAME: Final = "name"
CONF_PERIODS: Final = "periods"
CONF_DAYS: Final = "days"
CONF_START: Final = "start"
CONF_END: Final = "end"
CONF_PRICE: Final = "price"
CONF_AMOUNT: Final = "amount"
CONF_MONTHS: Final = "months"
WEEKDAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass(frozen=True, slots=True, kw_only=True)
class Provider:
    """One way to reach a language model."""

    id: str
    name: str
    base_url: str = ""
    models: tuple[str, ...] = ()  # the first one is the default
    low_reasoning: tuple[str, ...] = ()  # model prefixes that accept reasoning_effort "low"
    api_key_url: str = ""
    key_required: bool = True
    timeout: int = 180  # single replies have taken from 3 to 76 seconds


PROVIDER_MISTRAL: Final = "mistral"
PROVIDER_GOOGLE: Final = "google"
PROVIDER_OPENAI_COMPATIBLE: Final = "openai_compatible"
PROVIDER_AI_TASK: Final = "ai_task"

PROVIDERS: Final[Mapping[str, Provider]] = {
    provider.id: provider
    for provider in (
        Provider(
            id=PROVIDER_MISTRAL,
            name="Mistral",
            base_url="https://api.mistral.ai/v1",
            models=("mistral-5-flash", "mistral-5-nano", "mistral-large-4"),
            low_reasoning=("mistral-5", "mistral-large-4"),
            api_key_url="https://console.mistral.ai/api-keys",
        ),
        Provider(
            id=PROVIDER_GOOGLE,
            name="Google Gemini",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            models=("gemini-helium", "gemini-3.5-flash-lite", "gemini-4-neon"),
            low_reasoning=("gemini-",),
            api_key_url="https://aistudio.google.com/apikey",
        ),
        Provider(
            id=PROVIDER_OPENAI_COMPATIBLE,
            name="OpenAI-compatible server",
            key_required=False,
            timeout=900,  # a local model on a small computer is slow
        ),
        Provider(id=PROVIDER_AI_TASK, name="AI Task", key_required=False),
    )
}

STATUS_READY: Final = "ready"
STATUS_WAITING_FOR_KEY: Final = "waiting_for_key"
STATUS_READING: Final = "reading"
STATUS_ERROR: Final = "error"
STATUSES: Final = (STATUS_READY, STATUS_WAITING_FOR_KEY, STATUS_READING, STATUS_ERROR)

STORAGE_VERSION: Final = 1
PDF_DIR_NAME: Final = f"{DOMAIN}_pdfs"
MAX_UPLOAD_BYTES: Final = 25 * 1024 * 1024
MAX_UPLOAD_TOTAL_BYTES: Final = 100 * 1024 * 1024
MAX_UPLOAD_FILES: Final = 24
UPDATE_INTERVAL_MINUTES: Final = 60

_DEFAULTS: Final[Mapping[str, Any]] = {
    CONF_PROVIDER: PROVIDER_MISTRAL,
    CONF_BACKUP_PROVIDER: BACKUP_NONE,
    CONF_PROVIDERS: {},
    **dict.fromkeys(METER_FIELDS, ()),
    CONF_MARKET_PRICE_ENTITY: None,
    CONF_GAS_MARKET_PRICE_ENTITY: None,
    CONF_GAS_UNIT: "m³",
    CONF_BILLING_CYCLE: BILLING_CYCLE_AUTO,
    CONF_ELECTRICITY_VAT: None,
    CONF_GAS_VAT: None,
    CONF_GRID_LOSSES: None,
    CONF_ELECTRICITY_NETWORK: None,
    CONF_ELECTRICITY_NETWORK_MONTHLY: None,
    CONF_GAS_NETWORK: None,
    CONF_GAS_NETWORK_MONTHLY: None,
    CONF_CLIMATE_ENTITY: None,
    CONF_SCHEDULE_ENTITY: None,
    CONF_COMFORT_TEMPERATURE: None,
    CONF_SETBACK_TEMPERATURE: None,
    CONF_SHIFTABLE_DEVICES: (),
}


def get_entry_config(entry: ConfigEntry) -> dict[str, Any]:
    """Return defaults, entry data and options as one dict, meters as lists."""
    config = {**_DEFAULTS, **entry.data, **entry.options}
    for field in METER_FIELDS:
        config[field] = list(config[field] or ())
    return config


def get_time_bands(entry: ConfigEntry) -> list[dict[str, Any]]:
    """Return the configured tariff bands, in the order they were added."""
    return [
        dict(subentry.data)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_TIME_BAND
    ]


def get_yearly_fees(entry: ConfigEntry) -> list[dict[str, Any]]:
    """Return the configured yearly fees."""
    return [
        dict(subentry.data)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_YEARLY_FEE
    ]
