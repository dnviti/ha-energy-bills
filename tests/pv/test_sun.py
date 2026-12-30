"""Production of the panels: PVGIS client, estimate without PVGIS, cache on disk."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
import math
from zoneinfo import ZoneInfo

import aiohttp
import pytest

from custom_components.energy_bills.pv.calendar_year import (
    fill_gaps,
    hour_index,
    month_sums,
    scale_months,
    to_local_year,
)
from custom_components.energy_bills.pv.pvgis import API_URL, PvgisError, async_fetch_plane
from custom_components.energy_bills.pv.sun_estimate import (
    estimate_plane,
    estimate_temperature,
    plane_from_yields,
)
from custom_components.energy_bills.pv.sun_store import SunStore
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .conftest import LATITUDE, LONGITUDE, hourly_answer, monthly_answer, query

BERLIN = ZoneInfo("Europe/Berlin")


async def _fetch(hass, tilt=30, azimuth=180):
    return await async_fetch_plane(
        async_get_clientsession(hass), LATITUDE, LONGITUDE, tilt, azimuth
    )


@pytest.fixture(autouse=True)
async def _home(hass):
    await hass.config.async_update(
        latitude=48.004, longitude=10.997, time_zone="Europe/Berlin", currency="EUR"
    )


async def test_client_reads_months_hours_and_temperature(hass, pvgis) -> None:
    """Long-term months and one real year come from the same database."""
    plane = await _fetch(hass, tilt=20, azimuth=90)
    assert sum(plane.monthly) == pytest.approx(1260, abs=0.1)
    assert (len(plane.hourly), plane.year, plane.database) == (8760, 2023, "PVGIS-SARAH3")
    assert plane.hourly[12] == (datetime(2023, 1, 1, 12, tzinfo=UTC), 0.6)
    monthly, hourly = (query(call) for call in pvgis.mock_calls)
    assert (monthly["angle"], monthly["aspect"], monthly["loss"]) == ("20", "-90", "0")
    assert "raddatabase" not in monthly
    assert (hourly["raddatabase"], hourly["startyear"], hourly["endyear"]) == (
        "PVGIS-SARAH3",
        "2023",
        "2023",
    )


async def test_client_avoids_leap_years(hass, aioclient_mock) -> None:
    """The planner's year has 365 days."""
    aioclient_mock.get(f"{API_URL}/PVcalc", json=monthly_answer(2024))
    aioclient_mock.get(f"{API_URL}/seriescalc", json=hourly_answer(2023))
    assert (await _fetch(hass)).year == 2023
    assert query(aioclient_mock.mock_calls[1])["startyear"] == "2023"


async def test_client_falls_back_to_the_world_database(hass, aioclient_mock) -> None:
    """A place the regional database does not cover is asked to ERA5."""
    refusal = {"message": "Location not covered by the radiation database", "status": 400}
    aioclient_mock.get(
        f"{API_URL}/PVcalc",
        params={"raddatabase": "PVGIS-ERA5"},
        json=monthly_answer(database="PVGIS-ERA5"),
    )
    aioclient_mock.get(f"{API_URL}/PVcalc", status=HTTPStatus.BAD_REQUEST, json=refusal)
    aioclient_mock.get(f"{API_URL}/seriescalc", json=hourly_answer(database="PVGIS-ERA5"))
    assert (await _fetch(hass)).database == "PVGIS-ERA5"
    assert [query(call).get("raddatabase") for call in aioclient_mock.mock_calls] == [
        None,
        "PVGIS-ERA5",
        "PVGIS-ERA5",
    ]


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        # What PVGIS does during maintenance: every call is sent to a web page.
        ({"status": 302, "headers": {"Location": "https://example.org"}}, "unavailable"),
        ({"status": 503}, "unavailable"),
        ({"status": 429}, "unavailable"),
        ({"exc": TimeoutError()}, "unavailable"),
        ({"exc": aiohttp.ClientConnectionError()}, "unavailable"),
        ({"status": 400, "text": "Location over the sea"}, "not_covered"),
        ({"text": "<html>"}, "bad_answer"),
        ({"json": {"outputs": {}}}, "bad_answer"),
    ],
)
async def test_client_explains_failures(hass, aioclient_mock, answer, code) -> None:
    """Each failure has a code the card can explain."""
    aioclient_mock.get(f"{API_URL}/PVcalc", **answer)
    with pytest.raises(PvgisError) as err:
        await _fetch(hass)
    assert err.value.code == code
    if "headers" in answer:
        assert "https://example.org" in str(err.value)


@pytest.mark.parametrize("damage", ["short", "text", "nan"])
async def test_client_refuses_damaged_series(hass, aioclient_mock, damage) -> None:
    """A partial year would silently lower the production."""
    series = hourly_answer()
    if damage == "short":
        series["outputs"]["hourly"].pop()
    else:
        series["outputs"]["hourly"][5]["P"] = "?" if damage == "text" else math.nan
    aioclient_mock.get(f"{API_URL}/PVcalc", json=monthly_answer())
    aioclient_mock.get(f"{API_URL}/seriescalc", json=series)
    with pytest.raises(PvgisError) as err:
        await _fetch(hass)
    assert err.value.code == "bad_answer"


async def test_store_keeps_planes_on_disk(hass, pvgis, hass_storage) -> None:
    """PVGIS is asked once; months match its long-term means; hours are local."""
    sun = await SunStore(hass).async_get(30, 180)
    assert sun["source"] == "pvgis"
    assert month_sums([v / 1000 for v in sun["hourly"]]) == pytest.approx(sun["monthly"], abs=0.5)
    winter, summer = sun["hourly"][:24], sun["hourly"][200 * 24 : 201 * 24]
    assert winter.index(max(winter)) == 13  # noon UTC on the clock of Berlin
    assert summer.index(max(summer)) == 14
    assert len(sun["temperature"]) == 8760
    assert pvgis.call_count == 2

    again = await SunStore(hass).async_get(30, 540)  # the same direction, after a restart
    assert again["hourly"] == sun["hourly"]
    assert pvgis.call_count == 2
    # The exact position of the house never leaves it.
    assert {(query(c)["lat"], query(c)["lon"]) for c in pvgis.mock_calls} == {("48.0", "11.0")}


async def test_store_estimates_while_pvgis_is_away(hass, aioclient_mock, freezer) -> None:
    """The planner works, says why it guesses, and does not insist."""
    aioclient_mock.get(f"{API_URL}/PVcalc", status=503)
    store = SunStore(hass)
    sun = await store.async_get(30, 180)
    assert (sun["source"], sun["error"]) == ("estimate", "unavailable")
    assert 800 < sum(sun["monthly"]) < 1700
    await store.async_get(30, 90)
    assert aioclient_mock.call_count == 1


async def test_store_prefers_old_data_to_an_estimate(hass, pvgis, hass_storage, freezer) -> None:
    """Data older than a year are refreshed, and kept if PVGIS does not answer."""
    first = await SunStore(hass).async_get(30, 180)
    freezer.tick(timedelta(days=366))
    pvgis.clear_requests()
    pvgis.get(f"{API_URL}/PVcalc", exc=TimeoutError())
    sun = await SunStore(hass).async_get(30, 180)
    assert pvgis.call_count == 1
    assert sun["hourly"] == first["hourly"]
    assert "error" not in sun


async def test_manual_yields_never_contact_pvgis(hass, pvgis) -> None:
    """Typed yields are those of the reference plane; others change with the angle."""
    yields = [60.0, 70, 110, 130, 140, 145, 150, 140, 115, 90, 60, 50]
    store = SunStore(hass)
    south, north = await store.async_get(30, 180, yields), await store.async_get(30, 0, yields)
    assert south["source"] == "manual"
    assert south["monthly"] == pytest.approx(yields, abs=0.1)
    assert all(a < b for a, b in zip(north["monthly"], south["monthly"], strict=True))
    assert pvgis.call_count == 0


def _yearly(latitude: float, tilt: int, azimuth: int) -> float:
    return sum(estimate_plane(latitude, 10, tilt, azimuth, UTC))


def test_estimate_knows_geometry() -> None:
    """Directions and hemispheres rank as they should."""
    south, east, west, north = (_yearly(45, 30, azimuth) for azimuth in (180, 90, 270, 0))
    assert south > east > north
    assert east == pytest.approx(west, rel=0.02)
    assert _yearly(-45, 30, 0) == pytest.approx(south, rel=0.03)
    assert _yearly(45, 0, 180) == pytest.approx(_yearly(45, 0, 0))
    assert _yearly(5, 5, 180) > _yearly(60, 40, 180)
    june, december = (month_sums(estimate_plane(-35, 150, 30, 0, UTC))[m] for m in (5, 11))
    assert december > june
    # Beyond the polar circle the sun does not rise in December.
    assert month_sums(estimate_plane(75, 20, 30, 180, UTC))[11] == 0
    assert plane_from_yields(75, 20, 30, 180, UTC, [50.0] * 12)[0] == 0


def test_estimated_temperature_follows_the_seasons() -> None:
    """July is warm in the north and cold in the south; the tropics never need heating."""
    north, south, equator = (estimate_temperature(lat) for lat in (48, -48, 0))
    july = 195 * 24 + 12
    assert north[july] > 20
    assert south[july] < 10
    assert min(equator) > 16


def test_local_year_handles_clock_changes_and_leap_days() -> None:
    """The hour lost in spring stays empty, the one met twice in autumn is averaged."""
    start = datetime(2023, 12, 31, 23, tzinfo=UTC)
    rows = [(start + timedelta(hours=h), float(h % 24)) for h in range(366 * 24)]
    year = to_local_year(rows, BERLIN)
    spring, autumn = hour_index(datetime(2024, 3, 31, 2)), hour_index(datetime(2024, 10, 27, 2))
    assert [i for i, value in enumerate(year) if value is None] == [spring]
    assert year[autumn] == 1.5
    assert hour_index(datetime(2024, 2, 29, 5)) is None
    assert hour_index(datetime(2024, 3, 1)) == hour_index(datetime(2023, 3, 1)) == 59 * 24


def test_gaps_follow_the_same_month_and_hour() -> None:
    """A missing hour takes the mean of its month, a missing month the mean of the year."""
    year: list[float | None] = [None] * 8760
    for day in range(10):
        year[day * 24 + 8] = 2.0
    year[200 * 24 + 8] = 8.0
    filled = fill_gaps(year)
    assert (filled[20 * 24 + 8], filled[201 * 24 + 8]) == (2.0, 8.0)
    assert filled[100 * 24 + 8] == pytest.approx(28 / 11)
    assert filled[9] == 0
    assert sum(scale_months(filled, [10.0] * 12)) == pytest.approx(120)
