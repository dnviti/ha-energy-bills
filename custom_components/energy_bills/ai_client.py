"""Clients of the language models that read bills and offers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
import json
import logging
import re
import time
from typing import Any, Final

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_AI_TASK_ENTITY,
    CONF_API_KEY,
    CONF_BACKUP_PROVIDER,
    CONF_BASE_URL,
    CONF_MODEL,
    CONF_PROVIDER,
    CONF_PROVIDERS,
    PROVIDER_AI_TASK,
    PROVIDER_GOOGLE,
    PROVIDERS,
    Provider,
)
from .errors import BillsError
from .models import Bill, normalize_bill
from .offers import normalize_offer
from .prompts import PromptContext, bill_prompt, comparison_prompt, offer_prompt

_LOGGER = logging.getLogger(__name__)

MAX_OFFER_CHARS: Final = 24000
# Failures that will not go away by themselves: go straight to the backup for a while.
LASTING_REASONS: Final = frozenset({"invalid_auth", "no_credit", "no_subscription", "plan"})
BACKUP_FIRST_SECONDS: Final = 600
# Failures another model can solve. Refused content and malformed requests are not here.
BACKUP_REASONS: Final = LASTING_REASONS | {
    "invalid_model",
    "rate_limited",
    "unavailable",
    "timeout",
    "network",
    "bad_reply",
    "ai_task",
}
# Reasons with their own text in the config flow.
FLOW_ERRORS: Final = frozenset(
    {"invalid_auth", "no_credit", "no_subscription", "rate_limited", "unavailable"}
)


class AiClientError(BillsError):
    """The request failed, or the answer cannot be used."""

    def __init__(self, reason: str, *rejected: str, **placeholders: Any) -> None:
        """Remember the providers whose key was missing or rejected."""
        super().__init__(f"ai_{reason}", **placeholders)
        self.reason = reason
        self.rejected = rejected


def completions_url(base_url: str) -> str:
    """Return the chat endpoint of a base URL."""
    base = base_url.strip().rstrip("/")
    return base if base.endswith("/chat/completions") else f"{base}/chat/completions"


def models_url(base_url: str) -> str:
    """Return the endpoint that lists the models."""
    return f"{base_url.strip().rstrip('/').removesuffix('/chat/completions')}/models"


def _error_details(body: str) -> tuple[str, str]:
    """Return message and code from the usual error formats."""
    try:
        parsed = json.loads(body)
    except ValueError:
        return "", ""
    # Google's chat endpoint wraps the error object in a list.
    if isinstance(parsed, list) and parsed:
        parsed = parsed[0]
    if not isinstance(parsed, dict):
        return "", ""
    error = parsed["error"] if isinstance(parsed.get("error"), dict) else parsed
    message = error.get("message") or error.get("detail") or error.get("error") or ""
    return str(message), str(error.get("code") or "")


def api_error(provider: Provider, model: str, status: int, body: str) -> AiClientError:
    """Explain a failed request."""
    detail, code = _error_details(body)
    rejected: tuple[str, ...] = ()
    if code == "1910":
        reason = "plan"
    elif code == "1500" or status == 404:
        reason = "invalid_model"
    elif code == "2314":
        reason = "no_subscription"
    # Google answers 400 or 403 when the key is wrong, the others 401.
    elif (
        status == 401
        or (status == 403 and provider.id == PROVIDER_GOOGLE)
        or (status == 400 and "api key" in detail.lower())
    ):
        reason, rejected = "invalid_auth", (provider.id,)
    elif status == 402:
        reason = "no_credit"
    elif status == 429:
        reason = "rate_limited"
    elif status == 408 or status >= 500:
        reason = "unavailable"
    else:
        reason = "other"
    return AiClientError(
        reason, *rejected, provider=provider.name, model=model, status=status, detail=detail[:200]
    )


def _message_text(content: Any) -> str:
    """Return the text of the answer: some models send it in chunks, after their reasoning."""
    if isinstance(content, list):
        return "".join(
            str(c.get("text") or "")
            for c in content
            if isinstance(c, dict) and c.get("type") == "text"
        )
    return str(content or "")


def extract_json_object(content: str) -> dict[str, Any]:
    """Return the JSON object of an answer, also inside a code fence or other text."""
    text = content.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        try:
            data = json.loads(match.group(0)) if match else None
        except json.JSONDecodeError:
            data = None
    if not isinstance(data, dict):
        raise AiClientError("bad_reply")
    return data


class AiClient(ABC):
    """What the integration asks to a model, whoever runs it."""

    provider: Provider
    model: str

    @property
    @abstractmethod
    def ready(self) -> bool:
        """Return True if key, address and model are there."""

    @property
    def display_name(self) -> str:
        """Return a readable name of the model."""
        if self.model in self.provider.models:
            return self.model.replace("-", " ").title()
        return self.model or self.provider.name

    @abstractmethod
    async def async_validate(self) -> str | None:
        """Try the connection. Return the key of a config flow error, or None."""

    @abstractmethod
    async def _async_ask(self, task: str, instructions: str, content: str) -> str:
        """Return the text the model answers."""

    async def async_read_bill(self, text: str, filename: str, context: PromptContext) -> Bill:
        """Read the text of a bill."""
        raw = extract_json_object(
            await self._async_ask(
                "Read a utility bill",
                bill_prompt(context),
                f"File name: {filename}\n\nText of the bill:\n{text}",
            )
        )
        currency = str(raw.get("currency") or "").strip().upper()
        if re.fullmatch(r"[A-Z]{3}", currency) and currency != context.currency:
            raise BillsError("bill_currency", bill=currency, home=context.currency)
        raw |= {
            "id": None,
            "filename": filename,
            "source": self.model,
            "parsed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        return normalize_bill(raw)

    async def async_read_offer(
        self, text: str, source: str, context: PromptContext
    ) -> dict[str, Any]:
        """Read the text of an offer."""
        raw = extract_json_object(
            await self._async_ask(
                "Read an energy offer",
                offer_prompt(context),
                f"Source: {source}\n\nText of the offer:\n{text[:MAX_OFFER_CHARS]}",
            )
        )
        return normalize_offer({**raw, "id": None, "source": f"{self.model}: {source}"})

    async def async_compare(
        self, profile: Mapping[str, Any], wish: str, context: PromptContext
    ) -> dict[str, Any]:
        """Compare the offers, starting from costs that are already computed."""
        content = f"Profile and costs (JSON):\n{json.dumps(profile, ensure_ascii=False)}"
        if wish.strip():
            content += f"\n\nWish of the user: {wish.strip()}"
        raw = extract_json_object(
            await self._async_ask("Compare energy offers", comparison_prompt(context), content)
        )

        def texts(value: Any, limit: int) -> list[str]:
            items = value if isinstance(value, list) else []
            return [text for item in items if (text := str(item).strip())][:limit]

        notes = raw.get("offers") if isinstance(raw.get("offers"), dict) else {}
        return {
            "winner_offer_id": str(raw.get("winner_offer_id") or "current"),
            "headline": str(raw.get("headline") or "").strip(),
            "summary": texts(raw.get("summary"), 6),
            "offers": {
                str(offer_id): {
                    "risk": note["risk"] if note.get("risk") in ("low", "medium", "high") else None,
                    "pros": texts(note.get("pros"), 3),
                    "cons": texts(note.get("cons"), 3),
                    "verdict": str(note.get("verdict") or "").strip(),
                }
                for offer_id, note in notes.items()
                if isinstance(note, dict)
            },
            "tips": texts(raw.get("tips"), 5),
            "provider_name": self.provider.name,
            "model": self.model,
            "analyzed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }


class HttpClient(AiClient):
    """A service with the chat completions API of OpenAI."""

    def __init__(
        self, session: aiohttp.ClientSession, provider: Provider, settings: Mapping[str, Any]
    ) -> None:
        """Read the settings of this provider only."""
        self._session = session
        self.provider = provider
        self._api_key = str(settings.get(CONF_API_KEY) or "").strip()
        self.base_url = str(settings.get(CONF_BASE_URL) or "").strip() or provider.base_url
        self.model = str(settings.get(CONF_MODEL) or "").strip() or next(iter(provider.models), "")

    @property
    def ready(self) -> bool:
        """Return True if key, address and model are there."""
        return bool(
            self.base_url and self.model and (self._api_key or not self.provider.key_required)
        )

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    async def async_validate(self) -> str | None:
        """Ask for the list of models."""
        if self.provider.key_required and not self._api_key:
            return "missing_api_key"
        try:
            async with self._session.get(
                models_url(self.base_url),
                headers=self._headers,
                allow_redirects=False,  # key and text go only to the chosen address
                timeout=aiohttp.ClientTimeout(total=15),
            ) as response:
                if response.status < 300:
                    return None
                if response.status in (404, 405, 501) and not self.provider.key_required:
                    return None  # small servers do not list their models
                error = api_error(self.provider, self.model, response.status, await response.text())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.warning("Cannot reach %s: %s", self.provider.name, type(err).__name__)
            return "cannot_connect"
        _LOGGER.warning("%s refused the check: HTTP %s", self.provider.name, response.status)
        return error.reason if error.reason in FLOW_ERRORS else "cannot_connect"

    async def _async_ask(self, task: str, instructions: str, content: str) -> str:
        name = self.provider.name
        if not self.ready:
            missing = (self.provider.id,) if self.provider.key_required else ()
            raise AiClientError("missing_key", *missing, provider=name)
        payload: dict[str, Any] = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": content},
            ],
        }
        if self.provider.low_reasoning and self.model.startswith(self.provider.low_reasoning):
            payload["reasoning_effort"] = "low"

        status, body = await self._async_post(payload)
        if status == 400 and "response_format" in body and not self.provider.key_required:
            # Some local servers do not know this way to ask for JSON: the prompt is enough.
            del payload["response_format"]
            status, body = await self._async_post(payload)
        if status >= 300:
            raise api_error(self.provider, self.model, status, body)

        try:
            choice = json.loads(body)["choices"][0]
            message = choice.get("message") or {}
        except (ValueError, LookupError, TypeError, AttributeError) as err:
            raise AiClientError("bad_reply") from err
        if "content_filter" in str(choice.get("finish_reason")):
            raise AiClientError("refused", provider=name)
        return _message_text(message.get("content"))

    async def _async_post(self, payload: dict[str, Any]) -> tuple[int, str]:
        name, seconds = self.provider.name, self.provider.timeout
        try:
            async with self._session.post(
                completions_url(self.base_url),
                headers=self._headers,
                allow_redirects=False,  # key and text go only to the chosen address
                json=payload,
                timeout=aiohttp.ClientTimeout(total=seconds),
            ) as response:
                return response.status, await response.text()
        except TimeoutError as err:
            raise AiClientError("timeout", provider=name, seconds=seconds) from err
        except (aiohttp.ClientError, ValueError) as err:
            raise AiClientError("network", provider=name, detail=err) from err


class AiTaskClient(AiClient):
    """An AI Task entity: any model that Home Assistant already uses."""

    def __init__(
        self, hass: HomeAssistant, provider: Provider, settings: Mapping[str, Any]
    ) -> None:
        """Read the chosen entity."""
        self._hass = hass
        self.provider = provider
        self.model = str(settings.get(CONF_AI_TASK_ENTITY) or "")

    @property
    def ready(self) -> bool:
        """Return True if an entity was chosen."""
        return bool(self.model)

    @property
    def display_name(self) -> str:
        """Return the name of the entity."""
        state = self._hass.states.get(self.model)
        return state.name if state else self.model or self.provider.name

    async def async_validate(self) -> str | None:
        """Check that the entity exists."""
        return None if self._hass.states.get(self.model) else "missing_ai_task_entity"

    async def _async_ask(self, task: str, instructions: str, content: str) -> str:
        if not self.ready:
            raise AiClientError("missing_key", provider=self.provider.name)
        if "ai_task" not in self._hass.config.components:
            raise AiClientError("ai_task", entity=self.display_name, detail="AI Task is not loaded")
        from homeassistant.components import ai_task  # noqa: PLC0415  loaded only when in use

        try:
            result = await ai_task.async_generate_data(
                self._hass,
                task_name=task,
                entity_id=self.model,
                instructions=f"{instructions}\n\n{content}",
            )
        except HomeAssistantError as err:
            raise AiClientError("ai_task", entity=self.display_name, detail=err) from err
        return str(result.data)


def build_client(
    hass: HomeAssistant, config: Mapping[str, Any], provider_id: str | None = None
) -> AiClient:
    """Return the client of a provider, which sees only its own settings."""
    provider = PROVIDERS[provider_id or config[CONF_PROVIDER]]
    settings = config[CONF_PROVIDERS].get(provider.id, {})
    if provider.id == PROVIDER_AI_TASK:
        return AiTaskClient(hass, provider, settings)
    return HttpClient(async_get_clientsession(hass), provider, settings)


def build_backup_client(hass: HomeAssistant, config: Mapping[str, Any]) -> AiClient | None:
    """Return the client of the backup provider, or None without one that can be used."""
    backup = config.get(CONF_BACKUP_PROVIDER)
    if backup not in PROVIDERS or backup == config[CONF_PROVIDER]:
        return None
    client = build_client(hass, config, backup)
    return client if client.ready else None


class AiRequests:
    """Ask the main model and, when it fails, the backup: one attempt each."""

    def __init__(self) -> None:
        """Start with the main model."""
        self._lasting_error: AiClientError | None = None
        self._backup_first_until = 0.0

    async def async_ask[T](
        self,
        main: AiClient,
        backup: AiClient | None,
        ask: Callable[[AiClient], Awaitable[T]],
    ) -> tuple[T, AiClient, AiClientError | None]:
        """Return the answer, who gave it, and why the main model did not."""
        if backup is None:
            return await ask(main), main, None

        error = self._lasting_error if time.monotonic() < self._backup_first_until else None
        if error is None:
            try:
                return await ask(main), main, None
            except AiClientError as err:
                if err.reason not in BACKUP_REASONS and err.reason != "missing_key":
                    raise
                error = err
                if err.reason in LASTING_REASONS:
                    self._lasting_error = err
                    self._backup_first_until = time.monotonic() + BACKUP_FIRST_SECONDS

        _LOGGER.warning("%s failed (%s), using %s", main.model, error.reason, backup.model)
        try:
            return await ask(backup), backup, error
        except AiClientError as err:
            raise AiClientError(
                "both_failed",
                *error.rejected,
                *err.rejected,
                main=main.display_name,
                main_error=error,
                backup=backup.display_name,
                backup_error=err,
            ) from err
