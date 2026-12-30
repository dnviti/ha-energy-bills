"""Consumption, settings, forms and websocket commands of the solar planner."""

from __future__ import annotations

from datetime import timedelta
from types import MappingProxyType, SimpleNamespace
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energy_bills.const import DOMAIN
from custom_components.energy_bills.pv.calendar_year import hour_index
from custom_components.energy_bills.pv.const import DEFAULT_SETTINGS
from custom_components.energy_bills.pv.settings import effective_settings, parse_yields
from custom_components.energy_bills.pv.usage import (
    PlannerSources,
    async_find_sources,
    async_read_usage,
)
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import ConfigSubentry
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

ARRAY = {"name": "Roof", "kwp": 4.0, "tilt": 25, "azimuth": 200, "loss": 14.0}
BATTERY = {"name": "Cellar", "capacity": 8.0, "power": 4.0, "efficiency": 92.0}
ROOM = {"name": "Studio", "heating_kw": 1.5, "cooling_kw": 2.0, "cost": 1100.0}
NO_SENSORS = {
    "grid_import_entities": [],
    "grid_export_entities": [],
    "solar_production_entities": [],
}


@pytest.fixture(autouse=True)
async def _home(recorder_mock, enable_custom_integrations, hass):
    await hass.config.async_update(
        latitude=48.004, longitude=10.997, time_zone="Europe/Berlin", currency="EUR"
    )


async def _import(hass, statistic_id: str, days: int, kwh_at) -> None:
    """Store hourly statistics of an energy meter for the days before today."""
    start = dt_util.start_of_local_day() - timedelta(days=days)
    total, rows = 0.0, []
    for hour in range(days * 24):
        moment = dt_util.as_utc(start) + timedelta(hours=hour)
        total += kwh_at(dt_util.as_local(moment))
        rows.append({"start": moment, "state": total, "sum": total})
    async_import_statistics(
        hass,
        {
            "mean_type": 0,
            "has_sum": True,
            "name": None,
            "source": "recorder",
            "statistic_id": statistic_id,
            "unit_class": "energy",
            "unit_of_measurement": "Wh",
        },
        [{**row, "sum": row["sum"] * 1000, "state": row["state"] * 1000} for row in rows],
    )
    await async_wait_recording_done(hass)


async def _add_entry(hass, options: dict[str, Any] | None = None, items=()) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        data={},
        options=options or {},
        subentries_data=[
            ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=kind,
                title=data["name"],
                unique_id=None,
            ).as_dict()
            for kind, data in items
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


# --- consumption ---------------------------------------------------------------


async def test_usage_is_the_balance_of_all_meters(hass) -> None:
    """Consumption = bought + solar + battery out - sold - battery in, hour by hour."""
    await _import(hass, "sensor.bought", 40, lambda t: 1.0 if t.hour < 8 else 0.0)
    await _import(hass, "sensor.sold", 40, lambda t: 0.5 if t.hour == 12 else 0.0)
    await _import(hass, "sensor.solar", 40, lambda t: 2.0 if t.hour == 12 else 0.0)
    await _import(hass, "sensor.battery_in", 40, lambda t: 0.7 if t.hour == 12 else 0.0)
    await _import(hass, "sensor.battery_out", 40, lambda t: 0.6 if t.hour == 20 else 0.0)
    await _import(hass, "sensor.car", 40, lambda t: 0.4 if t.hour in (2, 20) else 0.0)
    sources = PlannerSources(
        grid_import=["sensor.bought"],
        grid_export=["sensor.sold"],
        solar=["sensor.solar"],
        battery_in=["sensor.battery_in"],
        battery_out=["sensor.battery_out"],
        ev=["sensor.car"],
    )
    usage = await async_read_usage(hass, sources, DEFAULT_SETTINGS)
    assert usage["measured_days"] == 40
    start = hour_index((dt_util.now() - timedelta(days=2)).replace(hour=0))
    day = usage["load"][start : start + 24]
    assert (day[3], day[10], day[12], day[20]) == pytest.approx((1.0, 0.0, 0.8, 0.6))
    assert usage["ev"][start + 20] == pytest.approx(0.4)
    assert usage["solar"][start + 12] == pytest.approx(2.0)
    # Other months were never measured: consumption is filled in, sunshine is not.
    other = (start + 180 * 24) % 8760
    assert usage["load"][other + 3] == pytest.approx(1.0)
    assert usage["solar"][other + 12] is None


async def test_usage_ignores_the_jump_of_a_replaced_meter(hass) -> None:
    """Years of energy in one hour are not a consumption."""
    await _import(hass, "sensor.bought", 35, lambda t: 9000.0 if (t.day, t.hour) == (15, 9) else 1)
    usage = await async_read_usage(
        hass, PlannerSources(grid_import=["sensor.bought"]), DEFAULT_SETTINGS
    )
    assert max(usage["load"]) == pytest.approx(1.0)


@pytest.mark.parametrize("days", [0, 5])
async def test_usage_without_history_is_a_typical_house(hass, days) -> None:
    """Too few days would be a caricature of the year."""
    if days:
        await _import(hass, "sensor.bought", days, lambda t: 3.0)
    usage = await async_read_usage(
        hass,
        PlannerSources(grid_import=["sensor.bought"]),
        {**DEFAULT_SETTINGS, "annual_consumption": 4200.0},
    )
    assert usage["measured_days"] == 0
    assert sum(usage["load"]) == pytest.approx(4200, abs=5)
    assert usage["solar"] is None
    assert usage["ev"] is None


async def test_sources_come_from_sensors_then_from_the_dashboard(hass) -> None:
    """Sensors of the integration win; the Energy dashboard fills the rest."""
    assert await async_setup_component(hass, "energy", {})
    from homeassistant.components.energy.data import async_get_manager

    manager = await async_get_manager(hass)
    await manager.async_update(
        {
            "energy_sources": [
                {"type": "grid", "stat_energy_from": "sensor.grid", "stat_energy_to": "sensor.sold",
                 "cost_adjustment_day": 0},
                {"type": "solar", "stat_energy_from": "sensor.roof", "config_entry_solar_forecast": None},
                {"type": "battery", "stat_energy_from": "sensor.out", "stat_energy_to": "sensor.in"},
                {"type": "battery", "stat_energy_to_home": "sensor.out2",
                 "stat_energy_from_solar": "sensor.in2"},
            ]
        }
    )  # fmt: skip
    config = {**NO_SENSORS, "grid_import_entities": ["sensor.meter"]}
    sources = await async_find_sources(hass, config, {"ev_entity": "sensor.car"})
    assert sources.load == {
        "sensor.meter": 1,
        "sensor.roof": 1,
        "sensor.out": 1,
        "sensor.out2": 1,
        "sensor.sold": -1,
        "sensor.in": -1,
        "sensor.in2": -1,
    }
    assert sources.ev == ["sensor.car"]


async def test_a_home_meter_replaces_the_balance(hass) -> None:
    """When the consumption itself is measured nothing has to be added up."""
    sources = PlannerSources(
        grid_import=["sensor.grid"], solar=["sensor.sun"], home=["sensor.home"]
    )
    assert sources.load == {"sensor.home": 1}
    assert PlannerSources(solar=["sensor.sun"]).load == {}


# --- settings ------------------------------------------------------------------


def test_settings_prefer_typed_values_then_bills_then_defaults(hass) -> None:
    """Every field may stay empty."""
    bills = {
        "prices": [
            {"id": "current", "name": None, "electricity": 0.22, "gas": None},
            {"id": "average_12m", "name": None, "electricity": 0.25, "gas": 1.1},
        ],
        "gas_12m": 640.0,
        "gas_unit": "m³",
        "gas_kwh_per_unit": 10.6,
    }
    empty, typed = (
        MockConfigEntry(domain=DOMAIN, options=options)
        for options in ({}, {"pv_planner": {"electricity_price": 0.4, "fuel_yearly": 0.0}})
    )
    hass.config.currency = "EUR"
    settings = effective_settings(hass, empty, bills)
    assert (settings["electricity_price"], settings["fuel_price"]) == (0.22, 1.1)
    assert (settings["fuel_yearly"], settings["fuel_kwh_per_unit"]) == (640.0, 9.54)
    assert not settings["costs_missing"]
    settings = effective_settings(hass, typed, bills)
    assert (settings["electricity_price"], settings["fuel_yearly"]) == (0.4, 0.0)
    # No made-up prices for a currency without defaults.
    hass.config.currency = "JPY"
    settings = effective_settings(hass, empty, {})
    assert settings["costs_missing"]
    assert settings["electricity_price"] == 0


def test_yields_accept_the_usual_ways_to_write_a_list() -> None:
    """Spaces, commas, or semicolons with decimal commas."""
    numbers = list(range(50, 62))
    assert parse_yields("") is None
    assert parse_yields(" ".join(map(str, numbers))) == numbers
    assert parse_yields(", ".join(map(str, numbers))) == numbers
    assert parse_yields("; ".join(f"{n},5" for n in numbers)) == [n + 0.5 for n in numbers]
    for wrong in ("1 2 3", "a " * 12, "-1 " * 12, "0 " * 12, "nan " * 12):
        with pytest.raises(ValueError):
            parse_yields(wrong)


# --- forms ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "item", "change"),
    [
        ("pv_array", ARRAY, {"kwp": 5.5}),
        ("pv_battery", BATTERY, {"capacity": 9.0}),
        ("pv_load", ROOM, {"cost": 900.0}),
    ],
)
async def test_items_are_added_and_changed(hass, kind, item, change) -> None:
    """Panels, batteries and rooms are subentries."""
    entry = await _add_entry(hass)
    flows = hass.config_entries.subentries
    form = await flows.async_init((entry.entry_id, kind), context={"source": "user"})
    assert (form["type"], form["step_id"], form["errors"]) == (FlowResultType.FORM, "user", {})
    result = await flows.async_configure(form["flow_id"], item)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    (subentry,) = entry.subentries.values()
    assert (subentry.title, dict(subentry.data)) == (item["name"], item)

    form = await flows.async_init(
        (entry.entry_id, kind),
        context={"source": "reconfigure", "subentry_id": subentry.subentry_id},
    )
    result = await flows.async_configure(form["flow_id"], {**item, **change, "name": "New name"})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    await hass.async_block_till_done()
    (subentry,) = entry.subentries.values()
    assert (subentry.title, subentry.data[next(iter(change))]) == (
        "New name",
        next(iter(change.values())),
    )


async def test_a_room_needs_some_power(hass) -> None:
    """A room without heating and cooling would do nothing."""
    entry = await _add_entry(hass)
    flows = hass.config_entries.subentries
    form = await flows.async_init((entry.entry_id, "pv_load"), context={"source": "user"})
    result = await flows.async_configure(
        form["flow_id"], {**ROOM, "heating_kw": 0, "cooling_kw": 0}
    )
    assert result["errors"] == {"base": "pv_load_empty"}
    result = await flows.async_configure(result["flow_id"], ROOM)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_a_room_may_have_no_price(hass) -> None:
    """An unknown price stays unknown: it is not a zero."""
    entry = await _add_entry(hass)
    flows = hass.config_entries.subentries
    form = await flows.async_init((entry.entry_id, "pv_load"), context={"source": "user"})
    room = {key: value for key, value in ROOM.items() if key != "cost"}
    result = await flows.async_configure(form["flow_id"], room)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert "cost" not in next(iter(entry.subentries.values())).data


async def test_options_keep_the_other_settings(hass) -> None:
    """The planner has its own step in the options and its own key."""
    entry = await _add_entry(hass, {"billing_cycle": 2})
    flows = hass.config_entries.options
    menu = await flows.async_init(entry.entry_id)
    assert "pv_planner" in menu["menu_options"]
    form = await flows.async_configure(menu["flow_id"], {"next_step_id": "pv_planner"})
    assert form["step_id"] == "pv_planner"
    groups = {"electricity": {"electricity_price": 0.31}, "heating": {}, "costs": {}, "car": {}}
    wrong = await flows.async_configure(
        form["flow_id"], {**groups, "sun": {"manual_yields": "1 2"}}
    )
    assert wrong["errors"] == {"base": "pv_yields_invalid"}
    done = await flows.async_configure(wrong["flow_id"], {**groups, "sun": {}})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"billing_cycle": 2, "pv_planner": {"electricity_price": 0.31}}


# --- websocket -----------------------------------------------------------------


async def _ask(client, **message) -> dict[str, Any]:
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def test_card_gets_a_complete_house(hass, hass_ws_client, pvgis) -> None:
    """All the card needs comes in one message, even with nothing configured but items."""
    entry = await _add_entry(
        hass, items=[("pv_array", ARRAY), ("pv_battery", BATTERY), ("pv_load", ROOM)]
    )
    client = await hass_ws_client(hass)
    answer = await _ask(client, type="energy_bills/pv/data")
    assert answer["success"], answer
    data = answer["result"]
    assert (data["entry_id"], data["currency"]) == (entry.entry_id, "EUR")
    assert data["reference"] == {"tilt": 30, "azimuth": 180}
    assert set(data["planes"]) == {"30/180", "25/200"}
    assert data["planes"]["25/200"]["source"] == "pvgis"
    assert len(data["planes"]["25/200"]["hourly"]) == 8760
    assert len(data["temperature"]) == len(data["usage"]["load"]) == 8760
    assert {k: v for k, v in data["arrays"][0].items() if k != "id"} == ARRAY
    assert data["batteries"][0]["capacity"] == 8.0
    assert data["loads"][0]["name"] == "Studio"
    assert data["missing"] == ["consumption_sensor"]

    answer = await _ask(
        client, type="energy_bills/pv/plane", entry_id=entry.entry_id, tilt=40, azimuth=90
    )
    assert answer["result"]["key"] == "40/90"
    assert pvgis.call_count == 6


async def test_card_works_with_nothing_and_no_internet(
    hass, hass_ws_client, aioclient_mock
) -> None:
    """No panels, no sensors, no PVGIS: estimates and an explanation."""
    aioclient_mock.get("https://re.jrc.ec.europa.eu/api/v5_3/PVcalc", exc=TimeoutError())
    await hass.config.async_update(currency="JPY")
    await _add_entry(hass)
    data = (await _ask(await hass_ws_client(hass), type="energy_bills/pv/data"))["result"]
    assert (data["arrays"], data["batteries"], data["loads"]) == ([], [], [])
    assert data["planes"]["30/180"]["error"] == "unavailable"
    assert data["missing"] == ["consumption_sensor", "costs"]


async def test_card_learns_what_is_not_described(hass, hass_ws_client, pvgis) -> None:
    """A measured battery without a description would make today's figures wrong."""
    await _add_entry(
        hass,
        {
            "grid_import_entities": ["sensor.grid"],
            "solar_production_entities": ["sensor.roof"],
            "pv_planner": {"manual_yields": "90 " * 12, "ev_entity": "sensor.car"},
        },
    )
    data = (await _ask(await hass_ws_client(hass), type="energy_bills/pv/data"))["result"]
    assert data["missing"] == ["consumption_history", "arrays"]
    assert data["planes"]["30/180"]["source"] == "manual"
    assert not {"ev_entity", "manual_yields"} & set(data["settings"])
    assert pvgis.call_count == 0


async def test_commands_refuse_unknown_entries_and_angles(hass, hass_ws_client) -> None:
    """Before the integration is set up the card says so."""
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)
    for message in (
        {"type": "energy_bills/pv/data"},
        {"type": "energy_bills/pv/data", "entry_id": "gone"},
        {"type": "energy_bills/pv/plane", "tilt": 30, "azimuth": 180},
    ):
        assert (await _ask(client, **message))["error"]["code"] == "not_found"
    for tilt, azimuth in ((91, 180), (30, 400), (30.5, 180)):
        answer = await _ask(client, type="energy_bills/pv/plane", tilt=tilt, azimuth=azimuth)
        assert answer["error"]["code"] == "invalid_format"


async def test_sunshine_is_deleted_with_the_last_entry(
    hass, hass_ws_client, pvgis, hass_storage
) -> None:
    """The file holds the position of the house: it must not stay behind."""
    first, second = await _add_entry(hass), await _add_entry(hass)
    client = await hass_ws_client(hass)
    await _ask(client, type="energy_bills/pv/data")
    assert "energy_bills.pv_sun" in hass_storage
    await hass.config_entries.async_remove(first.entry_id)
    assert "energy_bills.pv_sun" in hass_storage
    await hass.config_entries.async_remove(second.entry_id)
    assert "energy_bills.pv_sun" not in hass_storage
    # A new entry starts from nothing, not from what was in memory.
    await _add_entry(hass)
    await _ask(client, type="energy_bills/pv/data")
    assert "energy_bills.pv_sun" in hass_storage
    assert pvgis.call_count == 4


def test_bills_are_optional() -> None:
    """An entry that is not loaded has no prices to offer."""
    from custom_components.energy_bills.pv.settings import bills_data

    assert bills_data(SimpleNamespace(runtime_data=None)) == {}
