"""The integration inside a real Home Assistant."""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from datetime import timedelta
from io import BytesIO
import json
from pathlib import Path
import sys
from types import ModuleType
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohttp import FormData
from conftest import ENTRY_ID, GOOGLE_URL, MISTRAL_URL, entry_data, start_entry
import pytest
from pytest_homeassistant_custom_component.common import MockUser
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
from samples import FIXED_OFFER, WATER, chat, make_pdf, raw_bills

from custom_components.energy_bills import frontend
from custom_components.energy_bills.const import DOMAIN
from custom_components.energy_bills.errors import BillsError
from homeassistant.components.energy.data import async_get_manager
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

NEW_BILL = {
    "invoice_number": "INV104",
    "supplier": "Example Energy",
    "currency": "EUR",
    "issue_date": "2027-02-10",
    "period_start": "2026-12-01",
    "period_end": "2027-01-31",
    "total": 500.0,
    "electricity": {"total": 500.0, "kwh": 1400, "bands": {"Peak": 400, "Night": 1000}},
}
API = f"/api/{DOMAIN}/{ENTRY_ID}"


def reauth_flows(hass) -> list[Any]:
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    return [flow for flow in flows if flow["context"]["source"] == "reauth"]


async def import_meter(hass, statistic_id: str, unit: str, kwh_at, days: int = 40) -> None:
    """Store hourly statistics up to the hour before this one."""
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    total, rows = 0.0, []
    for hour in range(days * 24, 0, -1):
        start = end - timedelta(hours=hour)
        total += kwh_at(dt_util.as_local(start))
        rows.append({"start": start, "state": total, "sum": total})
    async_import_statistics(
        hass,
        {
            "mean_type": 0,
            "has_sum": True,
            "name": None,
            "source": "recorder",
            "statistic_id": statistic_id,
            "unit_class": "volume" if unit == "m³" else "energy",
            "unit_of_measurement": unit,
        },
        rows,
    )
    await async_wait_recording_done(hass)


async def test_empty_home_loads_and_says_what_is_missing(home, hass_storage, services):
    data = entry_data(providers={})
    entry = await start_entry(home, hass_storage, bills=[], data=data)
    assert entry.state is ConfigEntryState.LOADED
    assert reauth_flows(home) == []
    assert home.states.get("sensor.example_home_bill_reader").state == "waiting_for_key"
    assert home.states.get("sensor.example_home_next_bill").state == "unknown"
    assert home.states.get("sensor.example_home_cost_last_12_months").state == "unknown"
    assert home.states.get("sensor.example_home_archived_bills").state == "0"
    summary = entry.runtime_data.data
    assert (summary["can_read"], summary["bills"]) == (False, [])
    json.dumps(summary)
    assert services.mock_calls == []


async def test_entities(home, entry):
    state = home.states.get("sensor.example_home_cost_last_12_months")
    assert (state.state, state.attributes["unit_of_measurement"]) == ("1538.0", "EUR")
    assert state.attributes["entry_id"] == ENTRY_ID
    price = home.states.get("sensor.example_home_average_gas_price")
    assert price.attributes["unit_of_measurement"] == "EUR/m³"
    assert home.states.get("sensor.example_home_bill_reader").state == "ready"
    entities = er.async_entries_for_config_entry(er.async_get(home), ENTRY_ID)
    assert len(entities) == 18
    assert {e.translation_key for e in entities} >= {"status", "next_bill", "reread_bills"}


async def test_names_in_italian(home, hass_storage, services):
    home.config.language = "it"
    await start_entry(home, hass_storage)
    assert home.states.get("sensor.example_home_prossima_bolletta")


async def test_gas_in_kwh(home, hass_storage, services):
    entry = await start_entry(home, hass_storage, options={"gas_unit": "kWh"})
    state = home.states.get("sensor.example_home_gas_last_12_months")
    assert state.attributes["unit_of_measurement"] == "kWh"
    assert float(state.state) == pytest.approx(5512)
    assert entry.runtime_data.planner_data()["gas_kwh_per_unit"] == 1


async def test_market_price_sensor_moves_the_forecast(home, hass_storage, services):
    home.states.async_set("sensor.spot", "220", {"unit_of_measurement": "EUR/MWh"})
    entry = await start_entry(home, hass_storage, options={"market_price_entity": "sensor.spot"})
    coordinator = entry.runtime_data
    before = coordinator.analytics["annual_forecast"]["electricity"]
    assert coordinator.analytics["tariff"]["market"]["price"] == 0.22
    home.states.async_set("sensor.spot", "300", {"unit_of_measurement": "EUR/MWh"})
    await home.async_block_till_done(wait_background_tasks=True)
    await coordinator.async_refresh()
    assert coordinator.analytics["annual_forecast"]["electricity"] > before


@pytest.mark.freeze_time("2026-12-16 12:00:00+01:00")
async def test_meters_of_the_energy_dashboard(home, hass_storage, services):
    await home.config.async_set_time_zone("Europe/Rome")
    assert await async_setup_component(home, "energy", {})
    manager = await async_get_manager(home)
    await manager.async_update(
        {
            "energy_sources": [
                {
                    "type": "grid",
                    "stat_energy_from": "sensor.grid_in",
                    "stat_energy_to": "sensor.grid_out",
                    "cost_adjustment_day": 0,
                },
                {"type": "solar", "stat_energy_from": "sensor.sun"},
                {"type": "gas", "stat_energy_from": "sensor.gas"},
                {
                    "type": "battery",
                    "stat_energy_from": "sensor.battery_out",
                    "stat_energy_to": "sensor.battery_in",
                },
            ],
            "device_consumption": [{"stat_consumption": "sensor.car", "name": "Car"}],
        }
    )

    def noon(kwh: float):
        return lambda moment: kwh if moment.hour == 12 else 0.0

    await import_meter(home, "sensor.grid_in", "Wh", lambda moment: 500.0)
    await import_meter(home, "sensor.grid_out", "kWh", noon(2))
    await import_meter(home, "sensor.sun", "kWh", noon(6))
    await import_meter(home, "sensor.gas", "kWh", lambda moment: 1.06)
    await import_meter(home, "sensor.battery_in", "kWh", noon(3))
    await import_meter(home, "sensor.battery_out", "kWh", lambda m: 2.5 if m.hour == 20 else 0)
    await import_meter(home, "sensor.car", "kWh", lambda m: 1.0)

    entry = await start_entry(home, hass_storage, options={"shiftable_devices": ["sensor.car"]})
    analytics = entry.runtime_data.analytics
    bill = analytics["next_bill"]
    # 15 whole days and 12 hours, in Wh and in kWh of gas.
    assert bill["meter_kwh"] == pytest.approx(186)
    assert bill["meter_gas"] == pytest.approx(37.2, abs=0.1)
    assert bill["uses_meters"]
    day = analytics["profile"]["hourly"]
    assert day[12] == {
        "hour": 12,
        "band": "Peak",
        "imported_kwh": 0.5,
        "exported_kwh": 2.0,
        "solar_kwh": 6.0,
        "battery_kwh": 0.0,
        "house_kwh": 1.5,
    }
    assert day[20]["house_kwh"] == 3.0
    (car,) = analytics["profile"]["devices"]
    assert (car["name"], car["shiftable"]) == ("Car", True)
    assert analytics["solar_12m"]["months_covered"] == 1  # only November is complete
    assert analytics["profile"]["battery"]["roundtrip_percent"] == pytest.approx(83.3)


@pytest.mark.parametrize("expected_lingering_timers", [True])  # the schedule helper keeps one
async def test_heating_from_schedule_and_thermostat(home, hass_storage, services):
    blocks = [
        {"from": "06:00:00", "to": "08:00:00"},
        {"from": "18:00:00", "to": "24:00:00", "data": {"temperature": 21}},
    ]
    days = ("monday", "tuesday", "wednesday", "thursday", "friday")
    assert await async_setup_component(
        home,
        "schedule",
        {"schedule": {"heat": {"name": "Heat", **dict.fromkeys(days, blocks)}}},
    )
    home.states.async_set(
        "climate.home", "heat", {"temperature": 20.5, "current_temperature": 19.2}
    )
    options = {
        "climate_entity": "climate.home",
        "schedule_entity": "schedule.heat",
        "comfort_temperature": 20,
        "setback_temperature": 16,
    }
    entry = await start_entry(home, hass_storage, options=options)
    heating = entry.runtime_data.analytics["profile"]["heating"]
    assert (heating["source"], heating["target_c"], heating["current_c"]) == (
        "schedule",
        20.5,
        19.2,
    )
    assert heating["slots"] == [
        {"time": "00:00", "temperature": 16.0},
        {"time": "06:00", "temperature": 20.0},
        {"time": "08:00", "temperature": 16.0},
        {"time": "18:00", "temperature": 21.0},
    ]
    assert heating["average_c"] == pytest.approx(17.58, abs=0.01)


# --- API of the card ------------------------------------------------------


async def test_upload_read_again_and_delete(home, entry, services, hass_client):
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat(NEW_BILL))
    client = await hass_client()
    pdf = make_pdf(["Total 500.00"])
    answer = await client.post(f"{API}/bills?language=it", data={"file": BytesIO(pdf)})
    assert answer.status == 200
    body = await answer.json()
    (bill,) = body["bills"]
    bill_id = bill["id"]
    assert bill_id.startswith("inv_inv104_")
    assert body["answer"]["from_backup"] is False
    assert body["summary"]["archived_pdfs"] == 1
    request = services.mock_calls[-1][2]
    assert "code it" in request["messages"][0]["content"]
    assert "Total 500.00" in request["messages"][1]["content"]
    archived = Path(home.config.path("energy_bills_pdfs")) / ENTRY_ID / f"{bill_id}.pdf"
    assert archived.read_bytes() == pdf

    # The same document read again keeps its place, even if the number changes.
    services.clear_requests()
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat({**NEW_BILL, "invoice_number": "X"}))
    answer = await client.post(f"{API}/reread")
    assert [b["id"] for b in (await answer.json())["bills"]] == [bill_id]
    assert len(entry.runtime_data.bills) == 4

    answer = await client.delete(f"{API}/bills/{bill_id}")
    assert len((await answer.json())["summary"]["bills"]) == 3
    assert not archived.exists()
    answer = await client.delete(f"{API}/bills/{bill_id}?language=it")
    assert answer.status == 404
    assert (await answer.json())["error"] == "Questa bolletta non esiste più."


async def test_upload_reports_every_file(home, entry, services, hass_client):
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat(NEW_BILL))
    client = await hass_client()
    answer = await client.post(f"{API}/bills", data={"file": BytesIO(b"no pdf")})
    body = await answer.json()
    assert (answer.status, body["code"]) == (400, "pdf_invalid")
    assert home.states.get("sensor.example_home_bill_reader").state == "error"
    answer = await client.post(f"{API}/bills", json={"bill": WATER})
    assert (await answer.json())["summary"]["analytics"]["rolling_12m"]["other_services"] == 96.4
    answer = await client.post(f"{API}/bills", json={"bill": {"total": 3}})
    assert (await answer.json())["code"] == "bill_without_dates"
    answer = await client.post(
        f"{API}/bills",
        json={"bill": NEW_BILL, "pdf_base64": base64.b64encode(make_pdf(["x"])).decode()},
    )
    assert (await answer.json())["bills"][0]["has_pdf"]


async def test_offers_and_simulator(home, entry, services, hass_client):
    client = await hass_client()
    answer = await client.post(f"{API}/simulate", json={"changes": {"extra_kwh_month": 100}})
    body = await answer.json()
    assert body["result"]["annual"]["kwh"] > body["current"]["annual"]["kwh"] - 1
    assert body["result"]["annual"]["delta"] > 0
    assert len(body["evaluations"]) == 1

    offer = {**FIXED_OFFER, "name": "Better", "id": None}
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat(offer))
    answer = await client.post(f"{API}/offers", json={"text": "short"})
    assert (await answer.json())["code"] == "offer_text_too_short"
    answer = await client.post(f"{API}/offers", json={"text": "0.13 per kWh for 12 months"})
    offer_id = (await answer.json())["offer"]["id"]
    answer = await client.post(f"{API}/offers", data={"file": BytesIO(make_pdf(["0.13 per kWh"]))})
    (question,) = (await answer.json())["duplicates"]
    assert (question["kind"], question["existing"]["id"]) == ("offer", offer_id)
    answer = await client.post(f"{API}/offers", json={"offer": {**FIXED_OFFER, "name": "Typed"}})
    assert len((await answer.json())["summary"]["offers"]) == 3

    services.clear_requests()
    report = {"winner_offer_id": offer_id, "headline": "Change now", "summary": ["a"]}
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat(report))
    answer = await client.post(f"{API}/offers/compare", json={"wish": "a fixed price"})
    comparison = (await answer.json())["summary"]["comparison"]
    assert (comparison["headline"], comparison["model"]) == ("Change now", "mistral-5-flash")
    sent = services.mock_calls[-1][2]["messages"][1]["content"]
    assert "a fixed price" in sent
    assert "INV10" not in sent
    assert "Example Energy" not in sent

    # The advice goes away with the offer it recommends.
    answer = await client.delete(f"{API}/offers/{offer_id}")
    assert (await answer.json())["summary"]["comparison"] is None


async def test_api_needs_a_user_and_a_loaded_entry(home, entry, hass_client, hass_client_no_auth):
    assert (await (await hass_client_no_auth()).get(f"{API}/summary")).status == 401
    client = await hass_client()
    assert (await client.get(f"{API}/summary")).status == 200
    assert (await client.get(f"/api/{DOMAIN}/other/summary")).status == 404
    await home.config_entries.async_unload(ENTRY_ID)
    assert (await client.get(f"{API}/summary")).status == 404


async def test_bills_survive_a_restart(home, entry, hass_storage):
    await entry.runtime_data.async_import_bill(NEW_BILL)
    assert await home.config_entries.async_reload(ENTRY_ID)
    assert entry.runtime_data.bills[-1]["invoice_number"] == "INV104"
    assert len(hass_storage[f"{DOMAIN}.{ENTRY_ID}.bills"]["data"]["bills"]) == 4


async def test_same_number_of_another_supplier_is_another_bill(home, entry):
    await entry.runtime_data.async_import_bill(
        {**NEW_BILL, "invoice_number": "INV103", "supplier": "Other"}
    )
    assert len(entry.runtime_data.bills) == 4


# --- Models ---------------------------------------------------------------


async def test_backup_answers_and_the_rejected_key_is_asked(home, hass_storage, services):
    entry = await start_entry(home, hass_storage, data=entry_data(backup_provider="google"))
    services.post(f"{MISTRAL_URL}/chat/completions", status=401, json={"detail": "no"})
    services.post(f"{GOOGLE_URL}/chat/completions", json=chat({**FIXED_OFFER, "name": "New"}))
    await entry.runtime_data.async_read_offer("some text", "text")
    await home.async_block_till_done()
    answer = entry.runtime_data.data["last_answer"]
    assert (answer["model"], answer["from_backup"]) == ("gemini-helium", True)
    assert "Mistral rejected the key" in answer["backup_reason"]
    state = home.states.get("sensor.example_home_bill_reader")
    assert (state.state, state.attributes["answered_by_backup"]) == ("ready", True)

    (flow,) = reauth_flows(home)
    result = await home.config_entries.flow.async_configure(flow["flow_id"], {"api_key": "new"})
    assert result["reason"] == "reauth_successful"
    await home.async_block_till_done()
    assert entry.data["providers"]["mistral"]["api_key"] == "new"
    assert entry.data["providers"]["google"]["api_key"] == "google-key"
    assert reauth_flows(home) == []


async def test_error_text_follows_the_language(home, hass_storage, services):
    home.config.language = "it"
    entry = await start_entry(home, hass_storage, data=entry_data(backup_provider="google"))
    for url in (MISTRAL_URL, GOOGLE_URL):
        services.post(f"{url}/chat/completions", status=503)
    with pytest.raises(BillsError):
        await entry.runtime_data.async_read_offer("some text", "text")
    text = entry.runtime_data.data["last_error"]
    assert text.startswith("Non hanno risposto né Mistral 5 Flash né la riserva Gemini Helium.")
    assert "Google Gemini è sovraccarico (errore 503)" in text


async def test_ai_task_entity_reads_the_bill(home, hass_storage, services):
    home.states.async_set("ai_task.local", "unknown", {"friendly_name": "Local model"})
    data = {"provider": "ai_task", "backup_provider": "none"}
    data["providers"] = {"ai_task": {"ai_task_entity": "ai_task.local"}}
    entry = await start_entry(home, hass_storage, data=data)
    coordinator = entry.runtime_data
    pdf = make_pdf(["Total 500.00"])
    with pytest.raises(BillsError, match="Local model did not answer"):
        await coordinator.async_read_bill(pdf, "bill.pdf")
    home.config.components.add("ai_task")
    answer = AsyncMock()
    answer.return_value.data = json.dumps(NEW_BILL)
    with patch("homeassistant.components.ai_task.async_generate_data", answer):
        bill, _ = await coordinator.async_read_bill(pdf, "bill.pdf")
    assert bill["source"] == "ai_task.local"
    assert "Total 500.00" in answer.call_args.kwargs["instructions"]


# --- Actions, cards, diagnostics, other integrations ----------------------


async def test_actions(home, entry, services, tmp_path):
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat(NEW_BILL))
    path = tmp_path / "bill.pdf"
    path.write_bytes(make_pdf(["Total 500.00"]))
    call = home.services.async_call
    with pytest.raises(BillsError, match="may not read"):
        await call(DOMAIN, "read_bill", {"path": str(path)}, blocking=True)
    home.config.allowlist_external_dirs = {str(tmp_path)}
    bill = await call(DOMAIN, "read_bill", {"path": str(path)}, blocking=True, return_response=True)
    with pytest.raises(BillsError, match="saved already"):
        await call(DOMAIN, "read_bill", {"path": str(path)}, blocking=True)
    again = {"path": str(path), "replace": True}
    same = await call(DOMAIN, "read_bill", again, blocking=True, return_response=True)
    assert same["id"] == bill["id"]
    assert bill["invoice_number"] == "INV104"
    with pytest.raises(HomeAssistantError, match="Cannot read"):
        await call(DOMAIN, "read_bill", {"path": str(tmp_path / "no.pdf")}, blocking=True)
    await call(DOMAIN, "reread_bills", {}, blocking=True)
    await call(DOMAIN, "delete_bill", {"bill_id": bill["id"]}, blocking=True)
    await call(DOMAIN, "update_forecast", {"config_entry_id": ENTRY_ID}, blocking=True)
    with pytest.raises(BillsError):
        await call(DOMAIN, "update_forecast", {"config_entry_id": "other"}, blocking=True)
    await call(
        "button", "press", {"entity_id": "button.example_home_update_forecast"}, blocking=True
    )


async def test_cards_are_registered_once_and_updated(home, hass_storage, services):
    assert await async_setup_component(home, "lovelace", {})
    resources = home.data[LOVELACE_DATA].resources
    await resources.async_get_info()
    other = {"res_type": "module", "url": "/local/other.js"}
    old = {"res_type": "module", "url": "/energy_bills/energy-bills-card.js?v=old"}
    gone = {"res_type": "module", "url": "/energy_bills/gone.js"}
    for item in (other, old, old, gone):
        await resources.async_create_item(item)
    await start_entry(home, hass_storage)
    urls = [item["url"] for item in resources.async_items()]
    assert len(urls) == 1 + len(frontend.CARDS)
    assert urls[0] == "/local/other.js"
    assert all("?v=" in url and "old" not in url for url in urls[1:])
    assert await home.config_entries.async_remove(ENTRY_ID)
    assert [item["url"] for item in resources.async_items()] == ["/local/other.js"]


async def test_removing_the_entry_deletes_bills_and_pdfs(home, entry, hass_storage):
    await entry.runtime_data.async_import_bill(NEW_BILL, make_pdf(["x"]))
    folder = Path(home.config.path("energy_bills_pdfs")) / ENTRY_ID
    assert folder.is_dir()
    await home.config_entries.async_remove(ENTRY_ID)
    await home.async_block_till_done()
    assert not folder.exists()
    assert not folder.parent.exists()
    assert f"{DOMAIN}.{ENTRY_ID}.bills" not in hass_storage


async def test_diagnostics_hide_private_data(home, entry, hass_client):
    assert await async_setup_component(home, "diagnostics", {})
    text = json.dumps(await get_diagnostics_for_config_entry(home, hass_client, entry))
    for secret in ("mistral-key", "google-key", "Example Energy", "INV103", "Example Flex"):
        assert secret not in text


async def test_planner_data(home, entry):
    data = entry.runtime_data.planner_data()
    assert [p["id"] for p in data["prices"]] == [
        "current",
        "average_12m",
        f"offer:{entry.runtime_data.storage.offers[0]['id']}",
    ]
    # Four months of bills are not a year: the forecast is.
    assert data["gas_12m"] == entry.runtime_data.analytics["annual_forecast"]["gas_quantity"]
    assert data["gas_12m"] > 1000
    assert (data["gas_unit"], data["gas_kwh_per_unit"]) == ("m³", 10.6)


async def test_household_assistant_tool(home, entry, monkeypatch):
    @dataclass(frozen=True, slots=True, kw_only=True)
    class AssistantTool:
        """The interface of the other integration, which is not installed here."""

        name: str
        description: str
        parameters: dict
        keywords: str = ""
        private: bool = False
        speaker_permission: str | None = "private_data"
        handler: Any

    tools = ModuleType("custom_components.household_assistant.tools")
    tools.AssistantTool = AssistantTool
    package = ModuleType("custom_components.household_assistant")
    monkeypatch.setitem(sys.modules, package.__name__, package)
    monkeypatch.setitem(sys.modules, tools.__name__, tools)
    from custom_components.energy_bills.household_assistant import async_get_tools

    (tool,) = await async_get_tools(home)
    assert (tool.name, tool.private) == ("energy_bills_summary", False)
    admin = MockUser(is_owner=True).add_to_hass(home)
    answer = await tool.handler(home, admin, {})
    (found,) = answer["homes"]
    assert [row["service"] for row in found["bills"]] == ["electricity", "gas"] * 3
    assert found["last_12_months"]["total"] == 1538
    assert found["next_bill_estimate"]["fees"] == 18
    json.dumps(answer)

    answer = await tool.handler(home, admin, {"from": "2026-10-01", "to": "2027-05-01"})
    (found,) = answer["homes"]
    assert len(found["bills"]) == 2
    assert "2026-11-30" in found["missing"][0]
    with pytest.raises(BillsError):
        await tool.handler(home, admin, {"from": "yesterday"})
    # Somebody who may not see the entities does not see the bills.
    assert (await tool.handler(home, MockUser(), {}))["homes"] == []


# --- Nothing gets lost ----------------------------------------------------


def slow_model(services, answer: Any) -> tuple[asyncio.Event, asyncio.Event]:
    """Return two events: the model was asked, and it may answer."""
    asked, go = asyncio.Event(), asyncio.Event()

    async def reply(method, url, data):
        asked.set()
        await go.wait()
        return AiohttpClientMockResponse(method, url, json=chat(answer))

    services.post(f"{MISTRAL_URL}/chat/completions", side_effect=reply)
    return asked, go


async def test_reload_while_a_bill_is_read(home, entry, services, hass_client, hass_storage):
    asked, _ = slow_model(services, NEW_BILL)
    client = await hass_client()
    pdf = make_pdf(["Total 500.00"])
    upload = home.async_create_task(
        client.post(f"{API}/bills?language=it", data={"file": BytesIO(pdf)})
    )
    await asyncio.wait_for(asked.wait(), 5)
    old = entry.runtime_data
    assert await home.config_entries.async_reload(ENTRY_ID)
    answer = await upload
    body = await answer.json()
    assert (answer.status, body["code"]) == (409, "interrupted")
    assert "Riprova" in body["error"]

    # The old storage cannot write over the new one any more.
    new = entry.runtime_data
    assert new is not old
    await new.async_import_bill(WATER)
    with pytest.raises(BillsError):
        await old.async_import_bill(NEW_BILL)
    with pytest.raises(BillsError):
        await old.storage.async_save_offer({"id": "x", "created_at": ""})
    saved = hass_storage[f"{DOMAIN}.{ENTRY_ID}.bills"]["data"]["bills"]
    assert len(saved) == len(new.bills) == 4


async def test_reload_waits_for_a_bill_that_is_being_saved(home, entry, hass_storage):
    old = entry.runtime_data
    writing, go = asyncio.Event(), asyncio.Event()
    save = old.storage._async_save_bills

    async def slow_save():
        writing.set()
        await go.wait()
        await save()

    with patch.object(old.storage, "_async_save_bills", slow_save):
        saving = home.async_create_task(old.async_import_bill(NEW_BILL))
        await asyncio.wait_for(writing.wait(), 5)
        reload = home.async_create_task(home.config_entries.async_reload(ENTRY_ID))
        await asyncio.sleep(0.05)
        assert not reload.done()
        go.set()
        assert (await saving).document["invoice_number"] == "INV104"
        assert await reload
    assert "INV104" in [bill["invoice_number"] for bill in entry.runtime_data.bills]


async def test_removing_the_entry_while_a_bill_is_read(home, entry, services, hass_storage):
    asked, _ = slow_model(services, NEW_BILL)
    reading = home.async_create_task(
        entry.runtime_data.async_read_bill(make_pdf(["Total 500.00"]), "bill.pdf")
    )
    await asyncio.wait_for(asked.wait(), 5)
    await home.config_entries.async_remove(ENTRY_ID)
    with pytest.raises(BillsError):
        await reading
    assert not (Path(home.config.path("energy_bills_pdfs")) / ENTRY_ID).exists()
    assert f"{DOMAIN}.{ENTRY_ID}.bills" not in hass_storage


@pytest.mark.parametrize(
    ("action", "count"), [("replace", 3), ("keep", 4), ("other_meter", 4), ("discard", 3)]
)
async def test_a_bill_that_is_already_there_is_asked_about(home, entry, hass_client, action, count):
    client = await hass_client()
    # A corrected bill has its own number.
    again = {**raw_bills()[2], "total": 640.0, "invoice_number": "FIX", "issue_date": "2026-12-28"}
    answer = await client.post(f"{API}/bills", json={"bill": again})
    body = await answer.json()
    assert body["bills"] == []
    assert len(body["summary"]["bills"]) == 3
    (question,) = body["duplicates"]
    assert (question["existing"]["total"], question["new"]["total"]) == (620.0, 640.0)
    url = f"{API}/pending/{question['token']}"
    assert (await client.post(url, json={"action": "burn"})).status == 400
    answer = await client.post(url, json={"action": action})
    bills = (await answer.json())["summary"]["bills"]
    assert len(bills) == count
    assert len({bill["id"] for bill in bills}) == count
    meters = {bill["meter"] for bill in bills if bill["total"] == 640.0}
    assert meters == {"discard": set(), "other_meter": {"2"}}.get(action, {""})
    summary = (await (await client.get(f"{API}/summary")).json())["summary"]
    replaced = summary["analytics"]["replaced_bills"]
    assert len(replaced) == (1 if action == "keep" else 0)
    assert (640.0 in [bill["total"] for bill in bills]) is (action != "discard")
    assert (await client.post(url, json={"action": action})).status == 404


async def test_a_settlement_over_many_bills_replaces_none(home, entry, hass_client):
    bills = raw_bills()
    settlement = {
        "invoice_number": "YEAR",
        "period_start": bills[0]["period_start"],
        "period_end": bills[-1]["period_end"],
        "electricity": {"total": 900, "kwh": 3000},
    }
    settlement["period_start"] = bills[1]["period_start"]
    client = await hass_client()
    answer = await client.post(f"{API}/bills", json={"bill": settlement})
    (question,) = (await answer.json())["duplicates"]
    assert (question["count"], question["actions"]) == (2, ["keep", "other_meter", "discard"])
    url = f"{API}/pending/{question['token']}"
    assert (await client.post(url, json={"action": "replace"})).status == 400
    assert (await client.post(url, json={"action": "keep"})).status == 200
    assert len(entry.runtime_data.bills) == 4


@pytest.mark.parametrize("known_by", ["user", "supply_code"])
@pytest.mark.parametrize("action", ["keep", "replace"])
async def test_a_correction_goes_to_the_chosen_meter(home, entry, hass_client, action, known_by):
    def bill(number: str, kwh: int, day: int, code: str = "") -> dict:
        supply = {"supply_code": code} if known_by == "supply_code" else {}
        return {
            **NEW_BILL,
            "invoice_number": number,
            "issue_date": f"2027-02-{day:02}",
            "electricity": {"total": kwh / 4, "kwh": kwh, **supply},
            "gas": {},
            "total": kwh / 4,
        }

    client = await hass_client()
    coordinator = entry.runtime_data
    first = (await coordinator.async_import_bill(bill("P1", 300, 1, "XX001E1111"))).document
    second, question = await coordinator.async_import_bill(bill("P2", 100, 2, "XX001E2222"))
    if question:
        second = await coordinator.async_resolve(question["token"], "other_meter")

    answer = await client.post(f"{API}/bills", json={"bill": bill("P3", 80, 9)})
    (question,) = (await answer.json())["duplicates"]
    assert {b["id"] for b in question["meters"]} == {first["id"], second["id"]}
    assert "replace" in question["actions"]
    url = f"{API}/pending/{question['token']}"
    assert (await client.post(url, json={"action": action})).status == 400
    assert (await client.post(url, json={"action": action, "meter": "x"})).status == 400
    answer = await client.post(url, json={"action": action, "meter": second["id"]})
    assert answer.status == 200
    body = await answer.json()
    analytics = body["summary"]["analytics"]
    assert analytics["replaced_bills"] == ([second["id"]] if action == "keep" else [])
    counted = [
        b["electricity"]["kwh"]
        for b in body["summary"]["bills"]
        if b["invoice_number"].startswith("P") and b["id"] not in analytics["replaced_bills"]
    ]
    assert sorted(counted) == [80, 300]
    assert body["saved"]["electricity"]["supply"] == second["electricity"]["supply"]

    # A third meter on the same days gets a name of its own.
    if known_by == "user":
        _, question = await coordinator.async_import_bill(bill("P4", 10, 10))
        third = await coordinator.async_resolve(question["token"], "other_meter")
        assert third["meter"] == "3"


async def test_read_bill_cannot_choose_among_meters(home, entry, services, tmp_path):
    coordinator = entry.runtime_data
    await coordinator.async_import_bill(NEW_BILL)
    _, question = await coordinator.async_import_bill({**NEW_BILL, "invoice_number": "INV2"})
    await coordinator.async_resolve(question["token"], "other_meter")
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat({**NEW_BILL, "invoice_number": "3"}))
    path = tmp_path / "bill.pdf"
    path.write_bytes(make_pdf(["Total 500.00"]))
    home.config.allowlist_external_dirs = {str(tmp_path)}
    with pytest.raises(BillsError, match="several meters"):
        await home.services.async_call(
            DOMAIN, "read_bill", {"path": str(path), "replace": True}, blocking=True
        )
    assert len(coordinator.bills) == 5


async def test_other_supply_codes_are_other_meters(home, entry, hass_client):
    def bill(number: str, code: str) -> dict:
        return {
            **NEW_BILL,
            "invoice_number": number,
            "electricity": {"total": 50, "kwh": 100, "supply_code": code},
            "gas": {},
            "total": 50,
        }

    coordinator = entry.runtime_data
    assert (await coordinator.async_import_bill(bill("P1", "XX-001-E1111"))).document
    second = (await coordinator.async_import_bill(bill("P2", "XX 001 E2222"))).document
    assert second and "2222" not in str(second)
    assert (await coordinator.async_import_bill(bill("P3", "xx001e1111"))).document is None


async def test_a_bill_with_impossible_dates_is_refused(home, entry, hass_client):
    client = await hass_client()
    bad = {**NEW_BILL, "period_end": "9999-12-31"}
    answer = await client.post(f"{API}/bills", json={"bill": bad})
    assert (await answer.json())["code"] == "bill_dates_unlikely"
    assert await home.config_entries.async_reload(ENTRY_ID)


async def test_a_stored_bill_that_cannot_be_used_stays_on_disk(home, hass_storage, services):
    bad = {**raw_bills()[0], "invoice_number": "BAD", "period_end": "9999-12-31"}
    entry = await start_entry(home, hass_storage, bills=[*raw_bills(), bad])
    assert entry.state is ConfigEntryState.LOADED
    assert len(entry.runtime_data.bills) == 3
    await entry.runtime_data.async_import_bill(NEW_BILL)
    saved = hass_storage[f"{DOMAIN}.{ENTRY_ID}.bills"]["data"]["bills"]
    assert "BAD" in [bill["invoice_number"] for bill in saved]


async def test_a_very_long_number_is_saved(home, entry, hass_client):
    client = await hass_client()
    pdf = base64.b64encode(make_pdf(["x"])).decode()
    bill = {**NEW_BILL, "invoice_number": "7" * 300}
    answer = await client.post(f"{API}/bills", json={"bill": bill, "pdf_base64": pdf})
    assert (await answer.json())["bills"][0]["has_pdf"]


async def test_too_many_files(home, entry, services, hass_client):
    services.post(f"{MISTRAL_URL}/chat/completions", json=chat(NEW_BILL))
    client = await hass_client()
    form = FormData()
    for number in range(3):
        form.add_field("file", make_pdf(["x"]), filename=f"{number}.pdf")
    with patch("custom_components.energy_bills.views.MAX_UPLOAD_FILES", 2):
        body = await (await client.post(f"{API}/bills", data=form)).json()
    assert (len(body["bills"]), len(body["duplicates"]), len(body["errors"])) == (1, 1, 1)
    assert "at most 2" in body["errors"][0]["error"]


# --- Who may do what ------------------------------------------------------


async def test_planner_needs_permission_to_read(home, entry, services, hass_ws_client):
    stranger = await home.auth.async_create_user("Stranger", group_ids=[])
    token = await home.auth.async_create_refresh_token(stranger, "https://example.org/")
    client = await hass_ws_client(home, home.auth.async_create_access_token(token))
    for command in ({"type": f"{DOMAIN}/pv/data"}, {"type": f"{DOMAIN}/pv/plane"}):
        plane = {"tilt": 30, "azimuth": 180} if command["type"].endswith("plane") else {}
        await client.send_json_auto_id(command | plane)
        assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_read_only_users_can_look_and_not_change(home, entry, services, hass_client):
    async def client_of(group: str):
        user = await home.auth.async_create_user(group, group_ids=[group])
        token = await home.auth.async_create_refresh_token(user, "https://example.org/")
        return await hass_client(home.auth.async_create_access_token(token)), user

    reader, viewer = await client_of("system-read-only")
    summary = (await (await reader.get(f"{API}/summary")).json())["summary"]
    assert summary["can_change"] is False
    assert (await reader.post(f"{API}/simulate", json={})).status == 200
    assert (await reader.post(f"{API}/recalculate")).status == 200
    bill_id = summary["bills"][0]["id"]
    for call in (
        reader.delete(f"{API}/bills/{bill_id}"),
        reader.delete(f"{API}/offers/{summary['offers'][0]['id']}"),
        reader.post(f"{API}/bills", json={"bill": NEW_BILL}),
        reader.post(f"{API}/reread/{bill_id}"),
        reader.post(f"{API}/offers", json={"offer": FIXED_OFFER}),
        reader.post(f"{API}/offers/compare", json={}),
        reader.post(f"{API}/pending/x", json={"action": "keep"}),
    ):
        answer = await call
        assert (answer.status, (await answer.json())["code"]) == (403, "not_allowed")
    with pytest.raises(Unauthorized):
        await home.services.async_call(
            DOMAIN,
            "delete_bill",
            {"bill_id": bill_id},
            blocking=True,
            context=Context(user_id=viewer.id),
        )
    assert services.mock_calls == []
    assert len(entry.runtime_data.bills) == 3

    writer, _ = await client_of("system-users")
    assert (await writer.delete(f"{API}/bills/{bill_id}")).status == 200

    stranger = await home.auth.async_create_user("Stranger", group_ids=[])
    token = await home.auth.async_create_refresh_token(stranger, "https://example.org/")
    nobody = await hass_client(home.auth.async_create_access_token(token))
    assert (await nobody.get(f"{API}/summary")).status == 403


# --- Market prices --------------------------------------------------------


async def import_price(hass, days: int, mean: float) -> None:
    """Store hourly prices that go up and down around a mean."""
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    async_import_statistics(
        hass,
        {
            "mean_type": 1,
            "has_sum": False,
            "name": None,
            "source": "recorder",
            "statistic_id": "sensor.spot",
            "unit_class": None,
            "unit_of_measurement": "EUR/MWh",
        },
        [
            {
                "start": end - timedelta(hours=hour),
                "mean": mean + (50 if hour % 2 else -50),
                "min": 0.0,
                "max": 0.0,
            }
            for hour in range(days * 24, 0, -1)
        ],
    )
    await async_wait_recording_done(hass)


async def test_the_price_of_a_year_is_the_mean_of_a_month(home, hass_storage, services):
    await import_price(home, 40, 140.0)
    options = {"market_price_entity": "sensor.spot"}
    costs = []
    for now in ("-50", "900"):
        home.states.async_set("sensor.spot", now, {"unit_of_measurement": "EUR/MWh"})
        if not costs:
            entry = await start_entry(home, hass_storage, options=options)
        else:
            await entry.runtime_data.async_refresh()
        market = entry.runtime_data.analytics["tariff"]["market"]
        assert market["price"] == pytest.approx(0.14, abs=0.001)
        assert (market["price_now"], market["is_average"]) == (float(now) / 1000, True)
        costs.append(entry.runtime_data.analytics["annual_forecast"]["electricity"])
    assert costs[0] == costs[1]


async def test_a_price_without_history_is_marked(home, hass_storage, services):
    await import_price(home, 3, 140.0)
    home.states.async_set("sensor.spot", "200", {"unit_of_measurement": "EUR/MWh"})
    entry = await start_entry(home, hass_storage, options={"market_price_entity": "sensor.spot"})
    market = entry.runtime_data.analytics["tariff"]["market"]
    assert (market["price"], market["is_average"]) == (0.2, False)


async def test_a_price_in_another_currency_is_not_used(home, hass_storage, services):
    home.states.async_set("sensor.spot", "200", {"unit_of_measurement": "SEK/MWh"})
    entry = await start_entry(home, hass_storage, options={"market_price_entity": "sensor.spot"})
    market = entry.runtime_data.analytics["tariff"]["market"]
    assert (market["price"], market["unreadable"]) == (None, ["sensor.spot"])
