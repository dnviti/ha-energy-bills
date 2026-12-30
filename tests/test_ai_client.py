"""Requests to the models, their errors and the backup."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from samples import chat, raw_bills

from custom_components.energy_bills import ai_client
from custom_components.energy_bills.ai_client import AiClientError, AiRequests, HttpClient
from custom_components.energy_bills.const import PROVIDERS
from custom_components.energy_bills.errors import BillsError
from custom_components.energy_bills.prompts import (
    PromptContext,
    bill_prompt,
    comparison_prompt,
    offer_prompt,
)

MISTRAL, GOOGLE = PROVIDERS["mistral"], PROVIDERS["google"]
SERVER = PROVIDERS["openai_compatible"]
CONTEXT = PromptContext(country="IT", currency="EUR", language="it", bands=["Peak", "Night"])
BILL = {"invoice_number": "INV1", "issue_date": "2026-12-04", "total": 620.0, "currency": "EUR"}
CONFIG = {
    "provider": "mistral",
    "backup_provider": "google",
    "providers": {"google": {"api_key": "google-key"}, "mistral": {"api_key": "mistral-key"}},
}


class FakeResponse:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self._body = body

    async def text(self) -> str:
        return self._body

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None


class FakeSession:
    """Record requests and answer with the prepared responses, the last one for ever."""

    def __init__(self, status: int = 200, body: Any = "", error: Exception | None = None) -> None:
        self.answers = [(status, body if isinstance(body, str) else json.dumps(body))]
        self.error = error
        self.requests: list[tuple[str, dict]] = []

    def _answer(self, url: str, **kwargs: Any) -> FakeResponse:
        self.requests.append((url, json.loads(json.dumps(kwargs, default=str))))
        if self.error:
            raise self.error
        return FakeResponse(*(self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]))

    get = post = _answer


def client(session: FakeSession, provider=GOOGLE, **settings: str) -> HttpClient:
    return HttpClient(session, provider, {"api_key": "test-key", **settings})


async def read(session: FakeSession, provider=GOOGLE, **settings: str) -> dict:
    return await client(session, provider, **settings).async_read_bill("text", "bill.pdf", CONTEXT)


def mistral_error(message: str, code: str) -> dict:
    return {"object": "error", "message": message, "code": code}


def google_error(status: int, message: str) -> list:
    return [{"error": {"code": status, "message": message}}]


def test_prompts_know_the_home_and_name_no_supplier():
    prompts = [bill_prompt(CONTEXT), offer_prompt(CONTEXT), comparison_prompt(CONTEXT)]
    for prompt in prompts:
        assert "ISO code IT" in prompt
        assert "EUR" in prompt
        assert "code it" in prompt
    assert '"Peak", "Night"' in prompts[0]
    assert "{context" not in "".join(prompts)
    unknown = PromptContext(country=None, currency="USD", language="en")
    assert "unknown country" in bill_prompt(unknown)


@pytest.mark.parametrize(
    ("base", "chat_url", "models"),
    [
        (
            "https://a.example/v1/",
            "https://a.example/v1/chat/completions",
            "https://a.example/v1/models",
        ),
        (
            "https://a.example/v1/chat/completions",
            "https://a.example/v1/chat/completions",
            "https://a.example/v1/models",
        ),
    ],
)
def test_addresses(base, chat_url, models):
    assert ai_client.completions_url(base) == chat_url
    assert ai_client.models_url(base) == models


@pytest.mark.parametrize(
    ("provider", "model"), [(GOOGLE, "gemini-helium"), (MISTRAL, "mistral-5-flash")]
)
async def test_bill_request_and_result(provider, model):
    session = FakeSession(body=chat({**BILL, "id": "from-the-model"}))
    bill = await read(session, provider)
    assert bill["id"].startswith("inv_inv1_")
    assert (bill["total"], bill["source"]) == (620.0, model)
    assert session.requests[0][1]["allow_redirects"] is False
    assert bill["filename"] == "bill.pdf"
    url, request = session.requests[0]
    assert url == f"{provider.base_url}/chat/completions"
    assert request["json"]["model"] == model
    assert request["json"]["reasoning_effort"] == "low"
    assert request["json"]["response_format"] == {"type": "json_object"}


async def test_low_reasoning_only_where_accepted():
    session = FakeSession(body=chat(BILL))
    await read(session, MISTRAL, model="mistral-medium-3-5")
    assert "reasoning_effort" not in session.requests[0][1]["json"]


async def test_answer_in_chunks_after_the_reasoning():
    chunks = [
        {"type": "thinking", "thinking": [{"type": "text", "text": "{hm}"}]},
        {"type": "text", "text": f"```json\n{json.dumps(BILL)}\n```"},
    ]
    assert (await read(FakeSession(body=chat(chunks)), MISTRAL))["total"] == 620.0


async def test_bill_in_another_currency_is_refused():
    with pytest.raises(BillsError) as caught:
        await read(FakeSession(body=chat({**BILL, "currency": "chf"})))
    assert caught.value.parts == {"bill": "CHF", "home": "EUR"}


@pytest.mark.parametrize(
    ("provider", "status", "body", "reason", "check"),
    [
        (GOOGLE, 400, google_error(400, "Pass a valid API key"), "invalid_auth", "invalid_auth"),
        (GOOGLE, 401, "", "invalid_auth", "invalid_auth"),
        (GOOGLE, 403, "", "invalid_auth", "invalid_auth"),
        (GOOGLE, 402, "", "no_credit", "no_credit"),
        (GOOGLE, 429, "", "rate_limited", "rate_limited"),
        (GOOGLE, 503, "<html>busy</html>", "unavailable", "unavailable"),
        (GOOGLE, 404, google_error(404, "Not found"), "invalid_model", "cannot_connect"),
        (GOOGLE, 400, google_error(400, "Unknown field"), "other", "cannot_connect"),
        (MISTRAL, 401, {"detail": "Invalid API Key"}, "invalid_auth", "invalid_auth"),
        (MISTRAL, 400, mistral_error("Invalid model", "1500"), "invalid_model", "cannot_connect"),
        (MISTRAL, 403, mistral_error("Not in your tier", "1910"), "plan", "cannot_connect"),
        (MISTRAL, 402, mistral_error("Subscribe", "2314"), "no_subscription", "no_subscription"),
        (MISTRAL, 403, "", "other", "cannot_connect"),
        (MISTRAL, 422, {"detail": [{"msg": "bad"}]}, "other", "cannot_connect"),
        (SERVER, 302, "", "other", "cannot_connect"),  # never follow the text elsewhere
        (SERVER, 401, {"error": "no"}, "invalid_auth", "invalid_auth"),
        (SERVER, 404, "", "invalid_model", None),
    ],
)
async def test_errors_are_explained(provider, status, body, reason, check):
    settings = {"base_url": "http://192.0.2.10/v1", "model": "local"} if provider is SERVER else {}
    with pytest.raises(AiClientError) as caught:
        await read(FakeSession(status, body), provider, **settings)
    assert caught.value.reason == reason
    assert caught.value.rejected == ((provider.id,) if reason == "invalid_auth" else ())
    assert "test-key" not in str(caught.value.parts)
    assert await client(FakeSession(status, body), provider, **settings).async_validate() == check


@pytest.mark.parametrize(
    "body",
    [
        "<html>",
        chat("no JSON"),
        chat('{"total": '),
        chat("[1]"),
        chat(""),
        {},
        [],
        {"choices": [1]},
    ],
)
async def test_unreadable_replies(body):
    with pytest.raises(AiClientError) as caught:
        await read(FakeSession(body=body))
    assert caught.value.reason == "bad_reply"


async def test_missing_key_sends_nothing():
    session = FakeSession()
    with pytest.raises(AiClientError) as caught:
        await read(session, api_key="")
    assert (caught.value.reason, caught.value.rejected) == ("missing_key", ("google",))
    assert await client(session, api_key=" ").async_validate() == "missing_api_key"
    assert session.requests == []


async def test_own_server_without_key_and_without_json_mode():
    settings = {"api_key": "", "base_url": "http://192.0.2.10:11434/v1", "model": "local"}
    session = FakeSession(400, {"error": "'response_format.type' must be 'text'"})
    session.answers.append((200, json.dumps(chat(BILL))))
    assert (await read(session, SERVER, **settings))["source"] == "local"
    first, second = (request for _, request in session.requests)
    assert first["headers"] == {}
    assert "response_format" in first["json"]
    assert "response_format" not in second["json"]


# --- Backup ---------------------------------------------------------------


async def ask(requests: AiRequests, main: FakeSession, backup: FakeSession | None, **config: Any):
    config = {**CONFIG, **config}

    def session(_hass: Any) -> FakeSession:
        return sessions.pop(0)

    sessions = [main, backup or FakeSession()]
    hass = SimpleNamespace()
    with patch.object(ai_client, "async_get_clientsession", session):
        return await requests.async_ask(
            ai_client.build_client(hass, config),
            ai_client.build_backup_client(hass, config),
            lambda client: client.async_read_bill("text", "bill.pdf", CONTEXT),
        )


@pytest.mark.parametrize(
    "main",
    [
        FakeSession(402, mistral_error("", "2314")),
        FakeSession(402),
        FakeSession(403, mistral_error("", "1910")),
        FakeSession(401),
        FakeSession(400, mistral_error("", "1500")),
        FakeSession(429),
        FakeSession(503),
        FakeSession(error=TimeoutError()),
        FakeSession(error=aiohttp.ClientError("network")),
        FakeSession(body=chat("no JSON")),
        FakeSession(body=chat("")),
    ],
)
async def test_backup_answers_once_with_its_own_key(main):
    backup = FakeSession(body=chat(BILL))
    bill, used, error = await ask(AiRequests(), main, backup)
    assert (bill["total"], bill["source"], used.display_name) == (
        620.0,
        "gemini-helium",
        "Gemini Helium",
    )
    assert error.reason in ai_client.BACKUP_REASONS
    ((main_url, main_request),), ((backup_url, backup_request),) = main.requests, backup.requests
    assert "api.mistral.ai" in main_url
    assert main_request["headers"]["Authorization"] == "Bearer mistral-key"
    assert "googleapis.com" in backup_url
    assert backup_request["headers"]["Authorization"] == "Bearer google-key"


@pytest.mark.parametrize(
    "main",
    [
        FakeSession(body={"choices": [{"finish_reason": "content_filter", "message": {}}]}),
        FakeSession(422, {"detail": "bad"}),
    ],
)
async def test_backup_does_not_repeat_refused_requests(main):
    backup = FakeSession(body=chat(BILL))
    with pytest.raises(AiClientError):
        await ask(AiRequests(), main, backup)
    assert backup.requests == []


@pytest.mark.parametrize(
    "config",
    [
        {"backup_provider": "none"},
        {"backup_provider": "mistral"},
        {"providers": {"mistral": {"api_key": "mistral-key"}}},
    ],
)
async def test_no_backup_without_choice_or_key(config):
    with pytest.raises(AiClientError) as caught:
        await ask(AiRequests(), FakeSession(503), None, **config)
    assert caught.value.reason == "unavailable"


async def test_both_fail(hass):
    with pytest.raises(AiClientError) as caught:
        await ask(AiRequests(), FakeSession(401), FakeSession(401))
    error = caught.value
    assert (error.parts["main"], error.parts["backup"]) == ("Mistral 5 Flash", "Gemini Helium")
    assert error.rejected == ("mistral", "google")


async def test_lasting_failure_skips_the_main_model_for_ten_minutes():
    requests, now = AiRequests(), 1000.0
    with patch.object(ai_client.time, "monotonic", lambda: now):
        await ask(requests, FakeSession(402), FakeSession(body=chat(BILL)))
        main = FakeSession(body=chat(BILL))
        now += 599
        _, used, error = await ask(requests, main, FakeSession(body=chat(BILL)))
        assert (used.model, error.reason, main.requests) == ("gemini-helium", "no_credit", [])
        now += 2
        _, used, error = await ask(requests, main, None)
        assert (used.model, error) == ("mistral-5-flash", None)


async def test_passing_failure_tries_the_main_model_next_time():
    requests = AiRequests()
    await ask(requests, FakeSession(503), FakeSession(body=chat(BILL)))
    _, used, error = await ask(requests, FakeSession(body=chat(BILL)), None)
    assert (used.model, error) == ("mistral-5-flash", None)


async def test_comparison_is_cleaned():
    answer = {
        "winner_offer_id": "x",
        "headline": " Change ",
        "summary": ["a", "", *"bcdefgh"],
        "offers": {"x": {"risk": "enormous", "pros": "no list", "verdict": 3}, "y": "broken"},
    }
    result = await client(FakeSession(body=chat(answer))).async_compare({}, "", CONTEXT)
    assert (result["headline"], len(result["summary"]), result["tips"]) == ("Change", 6, [])
    assert result["offers"] == {"x": {"risk": None, "pros": [], "cons": [], "verdict": "3"}}
    assert raw_bills()[0]["supplier"] not in bill_prompt(CONTEXT)
