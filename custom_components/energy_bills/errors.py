"""Errors with a text in the user's language."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN


class BillsError(HomeAssistantError):
    """An error whose text is under `exceptions` in the translations."""

    def __init__(self, key: str, **placeholders: Any) -> None:
        """Keep the raw placeholders: they may hold other errors."""
        super().__init__(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={k: str(v) for k, v in placeholders.items()},
        )
        self.key = key
        self.parts = placeholders


async def async_error_text(hass: HomeAssistant, err: Exception, language: str | None = None) -> str:
    """Return the text of an error in the given language, or in that of the server."""
    if not isinstance(err, BillsError):
        return str(err) or type(err).__name__
    parts = {
        name: await async_error_text(hass, part, language) if isinstance(part, Exception) else part
        for name, part in err.parts.items()
    }
    texts = await async_get_translations(
        hass, language or hass.config.language, "exceptions", [DOMAIN]
    )
    text = texts.get(f"component.{DOMAIN}.exceptions.{err.key}.message")
    return text.format(**parts) if text else str(err)
