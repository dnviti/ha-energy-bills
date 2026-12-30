"""HTTP API of the dashboard card. Every call needs a signed-in user."""

from __future__ import annotations

import base64
import binascii
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import wraps
from http import HTTPStatus
import logging
from typing import Any, ClassVar

from aiohttp import web

from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .access import may_change, may_read
from .const import DOMAIN, MAX_UPLOAD_BYTES, MAX_UPLOAD_FILES, MAX_UPLOAD_TOTAL_BYTES
from .coordinator import EnergyBillsCoordinator
from .errors import BillsError, async_error_text

_LOGGER = logging.getLogger(__name__)

MIN_OFFER_CHARS = 10
# 403 and not 401: a missing permission is not a failed login.
_STATUS = {
    "entry_not_loaded": HTTPStatus.NOT_FOUND,
    "bill_not_found": HTTPStatus.NOT_FOUND,
    "offer_not_found": HTTPStatus.NOT_FOUND,
    "pending_not_found": HTTPStatus.NOT_FOUND,
    "not_allowed": HTTPStatus.FORBIDDEN,
    "interrupted": HTTPStatus.CONFLICT,
}


def _handler(
    *,
    change: bool,
) -> Callable[[Callable[..., Awaitable[dict[str, Any]]]], Callable[..., Awaitable[web.Response]]]:
    """Find the coordinator, check the user, and answer in the language of the card."""

    def decorate(
        method: Callable[..., Awaitable[dict[str, Any]]],
    ) -> Callable[..., Awaitable[web.Response]]:
        @wraps(method)
        async def wrapper(
            self: HomeAssistantView, request: web.Request, entry_id: str, **parts: str
        ) -> web.Response:
            hass, user = request.app[KEY_HASS], request[KEY_HASS_USER]
            language = request.query.get("language")
            try:
                entry = hass.config_entries.async_get_entry(entry_id)
                if (
                    entry is None
                    or entry.domain != DOMAIN
                    or entry.state is not ConfigEntryState.LOADED
                ):
                    raise BillsError("entry_not_loaded")
                can_change = may_change(hass, user, entry)
                if not (can_change if change else may_read(hass, user, entry)):
                    raise BillsError("not_allowed")
                result = await method(self, request, entry.runtime_data, language, **parts)
            except BillsError as err:
                return self.json(
                    {"error": await async_error_text(hass, err, language), "code": err.key},
                    _STATUS.get(err.key, HTTPStatus.BAD_REQUEST),
                )
            if "summary" in result:
                result["summary"] = {**result["summary"], "can_change": can_change}
            return self.json(result)

        return wrapper

    return decorate


async def _async_json(request: web.Request) -> dict[str, Any]:
    if not request.can_read_body:
        return {}
    try:
        body = await request.json()
    except ValueError as err:
        raise BillsError("request_not_json") from err
    if not isinstance(body, dict):
        raise BillsError("request_not_json")
    return body


def _decode(content: Any) -> bytes:
    try:
        data = base64.b64decode(str(content), validate=True)
    except binascii.Error as err:
        raise BillsError("pdf_not_base64") from err
    if len(data) > MAX_UPLOAD_BYTES:
        raise BillsError("file_too_big", megabytes=MAX_UPLOAD_BYTES // 1024**2)
    return data


async def _async_files(request: web.Request) -> AsyncIterator[tuple[str, bytes]]:
    """Return the PDFs of a form one by one, so that only one is in memory."""
    count = total = 0
    async for part in await request.multipart():
        if getattr(part, "name", None) != "file":
            continue
        content = bytearray()
        while chunk := await part.read_chunk(65536):
            content.extend(chunk)
            if len(content) > MAX_UPLOAD_BYTES:
                raise BillsError("file_too_big", megabytes=MAX_UPLOAD_BYTES // 1024**2)
        if not content:
            continue
        count, total = count + 1, total + len(content)
        if count > MAX_UPLOAD_FILES or total > MAX_UPLOAD_TOTAL_BYTES:
            raise BillsError(
                "too_many_files",
                files=MAX_UPLOAD_FILES,
                megabytes=MAX_UPLOAD_TOTAL_BYTES // 1024**2,
            )
        yield part.filename or "document.pdf", bytes(content)
    if not count:
        raise BillsError("no_pdf")


class SummaryView(HomeAssistantView):
    """Bills, forecasts and offers."""

    url = f"/api/{DOMAIN}/{{entry_id}}/summary"
    name = f"api:{DOMAIN}:summary"

    @_handler(change=False)
    async def get(
        self, request: web.Request, coordinator: EnergyBillsCoordinator, language: str | None
    ) -> dict[str, Any]:
        """Return everything the card shows."""
        return {"summary": coordinator.data}


class RecalculateView(HomeAssistantView):
    """Read the meters again."""

    url = f"/api/{DOMAIN}/{{entry_id}}/recalculate"
    name = f"api:{DOMAIN}:recalculate"

    @_handler(change=False)
    async def post(
        self, request: web.Request, coordinator: EnergyBillsCoordinator, language: str | None
    ) -> dict[str, Any]:
        """Compute the forecast now."""
        await coordinator.async_refresh()
        return {"summary": coordinator.data}


class SimulateView(HomeAssistantView):
    """The next 12 months with other habits or another offer."""

    url = f"/api/{DOMAIN}/{{entry_id}}/simulate"
    name = f"api:{DOMAIN}:simulate"

    @_handler(change=False)
    async def post(
        self, request: web.Request, coordinator: EnergyBillsCoordinator, language: str | None
    ) -> dict[str, Any]:
        """Compute without changing anything."""
        body = await _async_json(request)
        changes = body.get("changes")
        return coordinator.simulate(
            changes if isinstance(changes, dict) else {}, str(body.get("offer_id") or "") or None
        )


class BillsView(HomeAssistantView):
    """Upload of PDFs, or of a bill that is already structured."""

    url = f"/api/{DOMAIN}/{{entry_id}}/bills"
    name = f"api:{DOMAIN}:bills"

    @_handler(change=True)
    async def post(
        self, request: web.Request, coordinator: EnergyBillsCoordinator, language: str | None
    ) -> dict[str, Any]:
        """Add one or more bills."""
        if not request.content_type.startswith("multipart/"):
            body = await _async_json(request)
            if not isinstance(body.get("bill"), dict):
                raise BillsError("no_pdf")
            pdf = _decode(body["pdf_base64"]) if body.get("pdf_base64") else None
            saved, duplicate = await coordinator.async_import_bill(body["bill"], pdf)
            return {
                "bills": [saved] if saved else [],
                "duplicates": [duplicate] if duplicate else [],
                "errors": [],
                "summary": coordinator.data,
            }

        hass = request.app[KEY_HASS]
        bills, duplicates, errors, first = [], [], [], None

        async def failed(err: BillsError, filename: str) -> None:
            nonlocal first
            first = first or err
            text = await async_error_text(hass, err, language)
            errors.append({"filename": filename, "error": text})

        try:
            async for filename, pdf in _async_files(request):
                try:
                    saved, duplicate = await coordinator.async_read_bill(
                        pdf, filename, language=language
                    )
                except BillsError as err:
                    await failed(err, filename)
                    continue
                if saved:
                    bills.append(saved)
                if duplicate:
                    duplicates.append({**duplicate, "filename": filename})
        except BillsError as err:  # the rest of the form cannot be read
            await failed(err, "")
        if first and not bills and not duplicates:
            raise first
        return {
            "bills": bills,
            "duplicates": duplicates,
            "errors": errors,
            "answer": coordinator.last_answer,
            "summary": coordinator.data,
        }


class PendingView(HomeAssistantView):
    """A document that may already be saved, waiting for a decision."""

    url = f"/api/{DOMAIN}/{{entry_id}}/pending/{{token}}"
    name = f"api:{DOMAIN}:pending"

    @_handler(change=True)
    async def post(
        self,
        request: web.Request,
        coordinator: EnergyBillsCoordinator,
        language: str | None,
        token: str,
    ) -> dict[str, Any]:
        """Replace the saved one, keep both, call it another meter, or discard it."""
        body = await _async_json(request)
        meter = str(body["meter"]) if body.get("meter") else None
        return {
            "saved": await coordinator.async_resolve(token, str(body.get("action")), meter),
            "summary": coordinator.data,
        }


class BillView(HomeAssistantView):
    """One saved bill."""

    url = f"/api/{DOMAIN}/{{entry_id}}/bills/{{bill_id}}"
    name = f"api:{DOMAIN}:bill"

    @_handler(change=True)
    async def delete(
        self,
        request: web.Request,
        coordinator: EnergyBillsCoordinator,
        language: str | None,
        bill_id: str,
    ) -> dict[str, Any]:
        """Delete the bill and its PDF."""
        await coordinator.async_delete_bill(bill_id)
        return {"summary": coordinator.data}


class RereadView(HomeAssistantView):
    """Read archived PDFs again."""

    url = f"/api/{DOMAIN}/{{entry_id}}/reread"
    extra_urls: ClassVar = [f"/api/{DOMAIN}/{{entry_id}}/reread/{{bill_id}}"]
    name = f"api:{DOMAIN}:reread"

    @_handler(change=True)
    async def post(
        self,
        request: web.Request,
        coordinator: EnergyBillsCoordinator,
        language: str | None,
        bill_id: str | None = None,
    ) -> dict[str, Any]:
        """Read one bill again, or all of them."""
        if bill_id:
            bills = [await coordinator.async_reread_bill(bill_id, language)]
        else:
            bills = await coordinator.async_reread_all(language)
        return {"bills": bills, "answer": coordinator.last_answer, "summary": coordinator.data}


class OffersView(HomeAssistantView):
    """Offers to compare."""

    url = f"/api/{DOMAIN}/{{entry_id}}/offers"
    name = f"api:{DOMAIN}:offers"

    @_handler(change=True)
    async def post(
        self, request: web.Request, coordinator: EnergyBillsCoordinator, language: str | None
    ) -> dict[str, Any]:
        """Add an offer from a PDF, from its text or typed by hand."""
        answer = None
        if request.content_type.startswith("multipart/"):
            filename, pdf = await anext(_async_files(request))
            saved = await coordinator.async_read_offer_pdf(pdf, filename, language)
            answer = coordinator.last_answer
        else:
            body = await _async_json(request)
            if "text" in body:
                text = str(body["text"]).strip()
                if len(text) < MIN_OFFER_CHARS:
                    raise BillsError("offer_text_too_short")
                saved = await coordinator.async_read_offer(text, "text", language)
                answer = coordinator.last_answer
            else:
                saved = await coordinator.async_save_offer(body.get("offer"))
        return {
            "offer": saved.document,
            "duplicates": [saved.duplicate] if saved.duplicate else [],
            "answer": answer,
            "summary": coordinator.data,
        }


class CompareView(HomeAssistantView):
    """An opinion on the offers."""

    url = f"/api/{DOMAIN}/{{entry_id}}/offers/compare"
    name = f"api:{DOMAIN}:compare"

    @_handler(change=True)
    async def post(
        self, request: web.Request, coordinator: EnergyBillsCoordinator, language: str | None
    ) -> dict[str, Any]:
        """Let the model compare the offers."""
        body = await _async_json(request)
        changes = body.get("changes")
        comparison = await coordinator.async_compare_offers(
            str(body.get("wish") or ""), changes if isinstance(changes, dict) else {}, language
        )
        return {
            "comparison": comparison,
            "answer": coordinator.last_answer,
            "summary": coordinator.data,
        }


class OfferView(HomeAssistantView):
    """One saved offer."""

    url = f"/api/{DOMAIN}/{{entry_id}}/offers/{{offer_id}}"
    name = f"api:{DOMAIN}:offer"

    @_handler(change=True)
    async def delete(
        self,
        request: web.Request,
        coordinator: EnergyBillsCoordinator,
        language: str | None,
        offer_id: str,
    ) -> dict[str, Any]:
        """Delete the offer."""
        await coordinator.async_delete_offer(offer_id)
        return {"summary": coordinator.data}


def async_register_views(hass: HomeAssistant) -> None:
    """Register the API. Called once."""
    for view in (
        SummaryView,
        RecalculateView,
        SimulateView,
        BillsView,
        BillView,
        PendingView,
        RereadView,
        OffersView,
        CompareView,
        OfferView,
    ):
        hass.http.register_view(view)
