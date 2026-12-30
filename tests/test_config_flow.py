"""Setup, options, new keys and subentries."""

from __future__ import annotations

from typing import Any

from conftest import ENTRY_ID, GOOGLE_URL, MISTRAL_URL, start_entry
import pytest

from custom_components.energy_bills.const import DOMAIN, get_entry_config
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component

SERVER = "http://192.0.2.10:11434/v1"
CLOUD = {"model": "mistral-5-flash", "base_url": MISTRAL_URL}


async def configure(hass, result, user_input):
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def start(hass, provider: str, backup: str = "none"):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "user"
    return await configure(
        hass, result, {"name": "Lake house", "provider": provider, "backup_provider": backup}
    )


async def reconfigure(hass, entry, provider: str, backup: str = "none"):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    return await configure(hass, result, {"provider": provider, "backup_provider": backup})


def keys(aioclient_mock) -> list[tuple[str, str | None]]:
    return [
        (url.host, (headers or {}).get("Authorization"))
        for _, url, _, headers in aioclient_mock.mock_calls
    ]


async def test_setup_without_key_and_meters(home, services):
    result = await start(home, "mistral")
    assert result["step_id"] == "mistral"
    assert result["description_placeholders"]["provider"] == "Mistral"
    result = await configure(home, result, CLOUD)
    assert result["step_id"] == "meters"
    result = await configure(home, result, {"gas_unit": "m³"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await home.async_block_till_done()
    assert result["title"] == "Lake house"
    assert result["result"].state is ConfigEntryState.LOADED
    assert services.mock_calls == []


async def test_setup_checks_keys_of_provider_and_backup(home, services):
    result = await start(home, "mistral", "google")
    services.clear_requests()
    services.get(f"{MISTRAL_URL}/models", status=401)
    result = await configure(home, result, {**CLOUD, "api_key": "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    services.clear_requests()
    for url in (MISTRAL_URL, GOOGLE_URL):
        services.get(f"{url}/models", json={"data": []})
    result = await configure(home, result, {**CLOUD, "api_key": " right "})
    assert result["step_id"] == "google"
    google = {"model": "gemini-helium", "base_url": GOOGLE_URL}
    result = await configure(home, result, google)
    assert result["errors"] == {"base": "missing_api_key"}
    result = await configure(home, result, {**google, "api_key": "other"})
    result = await configure(home, result, {"gas_unit": "m³"})
    await home.async_block_till_done()
    data = result["result"].data
    assert data["providers"]["mistral"]["api_key"] == "right"
    assert result["result"].runtime_data.data["backup_model"] == "gemini-helium"
    assert keys(services) == [
        ("api.mistral.ai", "Bearer right"),
        ("generativelanguage.googleapis.com", "Bearer other"),
    ]


async def test_backup_must_differ(home, services):
    result = await start(home, "google", "google")
    assert result["errors"] == {"backup_provider": "same_provider"}


@pytest.mark.parametrize(
    ("url", "error"),
    [
        (GOOGLE_URL, "wrong_provider_url"),
        ("http://api.mistral.ai/v1", "http_not_private"),
        ("api.mistral.ai", "invalid_url"),
    ],
)
async def test_a_key_never_goes_to_another_service_or_in_clear(home, services, url, error):
    result = await start(home, "mistral")
    result = await configure(home, result, {**CLOUD, "api_key": "key", "base_url": url})
    assert result["errors"] == {"base_url": error}
    assert services.mock_calls == []


async def test_own_server(home, services):
    services.get(f"{SERVER}/models", status=404)
    result = await start(home, "openai_compatible")
    assert result["step_id"] == "openai_compatible"
    result = await configure(home, result, {"base_url": SERVER, "model": "local"})
    result = await configure(home, result, {"gas_unit": "kWh"})
    await home.async_block_till_done()
    entry = result["result"]
    assert entry.runtime_data.can_read
    assert keys(services) == [("192.0.2.10", None)]

    # A key saved for a server does not follow the address to another one.
    result = await reconfigure(home, entry, "openai_compatible")
    result = await configure(home, result, {"base_url": SERVER, "model": "m", "api_key": "k"})
    assert result["reason"] == "reconfigure_successful"
    await home.async_block_till_done()
    assert entry.data["providers"]["openai_compatible"]["api_key"] == "k"
    other = "http://192.0.2.99/v1"
    services.get(f"{other}/models", json={})
    result = await reconfigure(home, entry, "openai_compatible")
    await configure(home, result, {"base_url": other, "model": "m"})
    await home.async_block_till_done()
    assert keys(services)[-1] == ("192.0.2.99", None)


@pytest.mark.parametrize(
    ("url", "error"),
    [
        ("http://models.example.org/v1", "http_not_private"),
        ("http://8.8.8.8/v1", "http_not_private"),
        ("http://10.0.0.5:1234/v1", None),
        ("http://box.local/v1", None),
        ("http://ollama:11434/v1", None),
        ("http://[fd00::5]/v1", None),
        ("https://models.example.org/v1", None),
    ],
)
async def test_http_only_at_home(home, services, url, error):
    services.get(f"{url}/models", json={})
    result = await start(home, "openai_compatible")
    result = await configure(home, result, {"base_url": url, "model": "m", "api_key": "k"})
    assert (result.get("errors") or {}).get("base_url") == error
    assert len(services.mock_calls) == (0 if error else 1)


async def test_a_cloud_key_does_not_follow_the_address(home, entry, services):
    result = await reconfigure(home, entry, "mistral")
    other = {**CLOUD, "base_url": "https://proxy.example.org/v1"}
    result = await configure(home, result, other)
    assert result["errors"] == {"base": "missing_api_key"}
    assert services.mock_calls == []
    assert entry.data["providers"]["mistral"]["base_url"] == MISTRAL_URL


async def test_ai_task_entity(home, services):
    result = await start(home, "ai_task")
    result = await configure(home, result, {"ai_task_entity": "ai_task.gone"})
    assert result["errors"] == {"base": "missing_ai_task_entity"}
    home.states.async_set("ai_task.local", "unknown")
    result = await configure(home, result, {"ai_task_entity": "ai_task.local"})
    assert result["step_id"] == "meters"


async def test_meters_of_the_energy_dashboard_are_suggested(home, services):
    from homeassistant.components.energy.data import async_get_manager

    home.config.country = "DE"
    assert await async_setup_component(home, "energy", {})
    await (await async_get_manager(home)).async_update(
        {
            "energy_sources": [
                {
                    "type": "grid",
                    "stat_energy_from": "sensor.day_rate",
                    "stat_energy_to": None,
                    "cost_adjustment_day": 0,
                },
                {
                    "type": "grid",
                    "stat_energy_from": "sensor.night_rate",
                    "stat_energy_to": None,
                    "cost_adjustment_day": 0,
                },
                {"type": "gas", "stat_energy_from": "utility:gas"},
            ]
        }
    )
    result = await configure(home, await start(home, "mistral"), CLOUD)
    suggested = {
        str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema
    }
    assert suggested["grid_import_entities"] == ["sensor.day_rate", "sensor.night_rate"]
    assert suggested["gas_meter_entities"] == []  # not an entity: followed when left empty
    defaults = result["data_schema"]({})
    assert defaults["gas_unit"] == "kWh"


async def test_switching_provider_keeps_every_key(home, entry, services):
    result = await reconfigure(home, entry, "google", "mistral")
    google = {"model": "gemini-helium", "base_url": GOOGLE_URL}
    result = await configure(home, result, google)
    result = await configure(home, result, CLOUD)
    assert result["reason"] == "reconfigure_successful"
    await home.async_block_till_done()
    assert entry.runtime_data.data["provider"] == "google"
    assert entry.runtime_data.data["backup_model"] == "mistral-5-flash"
    assert entry.data["providers"]["mistral"]["api_key"] == "mistral-key"


async def test_wrong_new_key_is_not_saved(home, entry, services):
    result = await entry.start_reauth_flow(home, data={"provider": "google"})
    assert result["description_placeholders"]["provider"] == "Google Gemini"
    services.clear_requests()
    services.get(f"{GOOGLE_URL}/models", status=400, json={"error": {"message": "API key invalid"}})
    result = await configure(home, result, {"api_key": "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data["providers"]["google"]["api_key"] == "google-key"


async def option_page(hass, page: str, user_input: dict[str, Any]):
    flow = hass.config_entries.options
    result = await flow.async_init(ENTRY_ID)
    assert result["type"] is FlowResultType.MENU
    assert page in result["menu_options"]
    result = await flow.async_configure(result["flow_id"], {"next_step_id": page})
    result = await flow.async_configure(result["flow_id"], user_input)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_option_pages_keep_what_the_others_saved(home, hass_storage, services):
    entry = await start_entry(home, hass_storage, options={"pv_planner": {"horizon": 20}})
    await option_page(home, "meters", {"grid_import_entities": ["sensor.a"], "gas_unit": "kWh"})
    await option_page(home, "tariff", {"billing_cycle": "1", "electricity_vat": 22})
    await option_page(home, "heating", {"climate_entity": "climate.home"})
    config = get_entry_config(entry)
    assert config["grid_import_entities"] == ["sensor.a"]
    assert (config["electricity_vat"], config["billing_cycle"]) == (22, "1")
    assert config["pv_planner"] == {"horizon": 20}
    analytics = entry.runtime_data.analytics
    assert (analytics["gas_unit"], len(analytics["forecast"])) == ("kWh", 12)
    assert analytics["tariff"]["electricity"]["vat"] == 0.22
    # An emptied field goes back to what the bills say.
    await option_page(home, "tariff", {"billing_cycle": "auto"})
    assert entry.runtime_data.analytics["tariff"]["electricity"]["vat"] == 0.1


async def test_appliances(home, hass_storage, services):
    from homeassistant.components.energy.data import async_get_manager

    entry = await start_entry(home, hass_storage)
    result = await home.config_entries.options.async_init(ENTRY_ID)
    assert "appliances" not in result["menu_options"]
    home.config_entries.options.async_abort(result["flow_id"])
    assert await async_setup_component(home, "energy", {})
    await (await async_get_manager(home)).async_update(
        {"device_consumption": [{"stat_consumption": "sensor.washer"}]}
    )
    await option_page(home, "appliances", {"shiftable_devices": ["sensor.washer"]})
    assert get_entry_config(entry)["shiftable_devices"] == ["sensor.washer"]


async def subentry(hass, kind: str, user_input: dict[str, Any], subentry_id: str | None = None):
    flow = hass.config_entries.subentries
    source = "reconfigure" if subentry_id else "user"
    context = {"source": source, **({"subentry_id": subentry_id} if subentry_id else {})}
    result = await flow.async_init((ENTRY_ID, kind), context=context)
    assert result["step_id"] == source
    result = await flow.async_configure(result["flow_id"], user_input)
    await hass.async_block_till_done()
    return result


async def test_bands_and_fees(home, entry):
    same = {"start": "10:00:00", "end": "10:00:00"}
    result = await subentry(home, "time_band", {"name": "Lunch", "periods": [same]})
    assert result["errors"] == {"periods": "period_empty"}
    result = await subentry(home, "time_band", {"name": "peak"})
    assert result["errors"] == {"name": "name_in_use"}
    lunch = {"days": ["sun"], "start": "12:00:00", "end": "14:00:00"}
    result = await subentry(home, "time_band", {"name": "Lunch", "periods": [lunch], "price": 0.1})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.runtime_data.analytics["bands"] == ["Peak", "Shoulder", "Night", "Lunch"]

    result = await subentry(home, "yearly_fee", {"name": "Radio", "amount": 60})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.runtime_data.analytics["annual_forecast"]["fees"] == 150
    fee = next(i for i, item in entry.subentries.items() if item.title == "Radio")
    result = await subentry(home, "yearly_fee", {"name": "Radio", "amount": 30}, fee)
    assert result["reason"] == "reconfigure_successful"
    assert entry.runtime_data.analytics["annual_forecast"]["fees"] == 120


async def test_every_subentry_type_opens(home, entry):
    types = entry.supported_subentry_types
    assert set(types) >= {"time_band", "yearly_fee", "pv_array", "pv_battery"}
