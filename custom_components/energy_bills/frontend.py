"""Dashboard cards: served by the integration and added to the dashboard resources."""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import logging
from pathlib import Path
from typing import Any, Final

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

WWW: Final = Path(__file__).parent / "www"
URL_BASE: Final = f"/{DOMAIN}"
# Add a file of the www folder here to have it served, registered and kept up to date.
CARDS: Final = ("energy-bills-card.js", "pv-planner-card.js")

_EXTRA_URLS: HassKey[list[str]] = HassKey(f"{DOMAIN}_extra_urls")


def _card_urls() -> dict[str, str]:
    """Return the address of each card, with a hash that changes with its content."""
    return {
        f"{URL_BASE}/{name}": f"{URL_BASE}/{name}?v="
        + hashlib.sha256((WWW / name).read_bytes()).hexdigest()[:12]
        for name in CARDS
        if (WWW / name).is_file()
    }


def _path(item: Mapping[str, Any]) -> str:
    return str(item.get("url", "")).partition("?")[0]


async def async_serve_cards(hass: HomeAssistant) -> None:
    """Make the files reachable. Called once."""
    await hass.http.async_register_static_paths([StaticPathConfig(URL_BASE, str(WWW), True)])


async def async_register_cards(hass: HomeAssistant) -> None:
    """Add the cards to the dashboard resources, or update their address."""
    urls = await hass.async_add_executor_job(_card_urls)
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None or not isinstance(lovelace.resources, ResourceStorageCollection):
        # Resources kept in YAML cannot be changed from here: load the cards on every page.
        if "frontend" in hass.config.components and _EXTRA_URLS not in hass.data:
            hass.data[_EXTRA_URLS] = list(urls.values())
            for url in urls.values():
                add_extra_js_url(hass, url)
        return

    resources = lovelace.resources
    await resources.async_get_info()  # loads them
    seen: set[str] = set()
    for item in list(resources.async_items()):
        path = _path(item)
        if not path.startswith(f"{URL_BASE}/"):
            continue
        if path not in urls or path in seen:
            await resources.async_delete_item(item["id"])
        elif item["url"] != urls[path]:
            await resources.async_update_item(item["id"], {"res_type": "module", "url": urls[path]})
        seen.add(path)
    for path, url in urls.items():
        if path not in seen:
            await resources.async_create_item({"res_type": "module", "url": url})


async def async_unregister_cards(hass: HomeAssistant) -> None:
    """Remove the cards from the resources, with the last entry."""
    for url in hass.data.pop(_EXTRA_URLS, []):
        remove_extra_js_url(hass, url)
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None or not isinstance(lovelace.resources, ResourceStorageCollection):
        return
    await lovelace.resources.async_get_info()
    for item in list(lovelace.resources.async_items()):
        if _path(item).startswith(f"{URL_BASE}/"):
            await lovelace.resources.async_delete_item(item["id"])
