"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

# pytest-aiohttp has fixtures with the same names: the order of loading must not matter.
from pytest_homeassistant_custom_component.plugins import (  # noqa: F401
    aiohttp_client,
    aiohttp_client_cls,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from samples import BANDS, FEE, FIXED_OFFER, raw_bills

from custom_components.energy_bills.const import DOMAIN, PROVIDERS
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant

ENTRY_ID = "entry1"
MISTRAL_URL = PROVIDERS["mistral"].base_url
GOOGLE_URL = PROVIDERS["google"].base_url


@pytest.fixture
def home(
    recorder_mock: Any,
    enable_custom_integrations: None,
    hass: HomeAssistant,
    tmp_path: Any,
) -> Generator[HomeAssistant]:
    """Home Assistant with a recorder, in Italy, with its own folder for PDFs."""
    hass.config.config_dir = str(tmp_path)
    hass.config.currency = "EUR"
    hass.config.country = "IT"
    hass.config.language = "en"
    return hass


@pytest.fixture
def services(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Cloud services that accept any key."""
    for url in (GOOGLE_URL, MISTRAL_URL):
        aioclient_mock.get(f"{url}/models", json={"data": []})
    return aioclient_mock


def entry_data(**changes: Any) -> dict[str, Any]:
    """Return the data of an entry with both cloud services set up."""
    return {
        "provider": "mistral",
        "backup_provider": "none",
        "providers": {
            "mistral": {
                "api_key": "mistral-key",
                "model": "mistral-5-flash",
                "base_url": MISTRAL_URL,
            },
            "google": {"api_key": "google-key", "model": "gemini-helium", "base_url": GOOGLE_URL},
        },
        **changes,
    }


async def start_entry(
    hass: HomeAssistant,
    storage: dict[str, Any],
    *,
    bills: list[dict[str, Any]] | None = None,
    data: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
) -> MockConfigEntry:
    """Load an entry with saved bills, an offer, three bands and a yearly fee."""
    saved = {"bills": raw_bills() if bills is None else bills}
    for name, content in (("bills", saved), ("offers", {"offers": [FIXED_OFFER]})):
        key = f"{DOMAIN}.{ENTRY_ID}.{name}"
        storage[key] = {"version": 1, "minor_version": 1, "key": key, "data": content}
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id=ENTRY_ID,
        title="Example home",
        data=data or entry_data(),
        options=options or {},
        subentries_data=[
            *(
                ConfigSubentryData(
                    data=band, subentry_type="time_band", title=band["name"], unique_id=None
                )
                for band in BANDS
            ),
            ConfigSubentryData(
                data=FEE, subentry_type="yearly_fee", title=FEE["name"], unique_id=None
            ),
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(ENTRY_ID)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def entry(
    home: HomeAssistant, hass_storage: dict[str, Any], services: Any
) -> MockConfigEntry:
    """Return a loaded entry."""
    return await start_entry(home, hass_storage)
