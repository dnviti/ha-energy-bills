"""Bills, forecasts and requests to the models of one config entry."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
import logging
import secrets
from typing import Any, Final, NamedTuple

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .ai_client import AiClient, AiClientError, AiRequests, build_backup_client, build_client
from .bands import build_week
from .const import (
    CONF_BACKUP_PROVIDER,
    CONF_CLIMATE_ENTITY,
    CONF_GAS_MARKET_PRICE_ENTITY,
    CONF_GAS_UNIT,
    CONF_MARKET_PRICE_ENTITY,
    CONF_NAME,
    CONF_PERIODS,
    CONF_SCHEDULE_ENTITY,
    DOMAIN,
    METER_FIELDS,
    PROVIDER_AI_TASK,
    STATUS_ERROR,
    STATUS_READING,
    STATUS_READY,
    STATUS_WAITING_FOR_KEY,
    UPDATE_INTERVAL_MINUTES,
    get_entry_config,
    get_time_bands,
    get_yearly_fees,
)
from .errors import BillsError, async_error_text
from .forecast import Telemetry, compute_analytics, next_cycle
from .models import (
    Bill,
    by_meter,
    latest_kwh_per_m3,
    normalize_bill,
    of_meter,
    with_gas_unit,
)
from .offers import evaluate_offers, normalize_offer, simulate
from .pdf_extractor import extract_text
from .prompts import PromptContext
from .store import BillStorage
from .telemetry import TelemetryReader

_LOGGER = logging.getLogger(__name__)

MAX_PENDING: Final = 10


@dataclass(frozen=True, slots=True)
class Pending:
    """A document that may already be saved: the user decides."""

    kind: str  # "bill" or "offer"
    document: dict[str, Any]
    existing: Sequence[Sequence[dict[str, Any]]]  # one group for each meter
    pdf: bytes | None = None


def _actions(waiting: Pending) -> list[str]:
    """Return what can be done with a document that may already be there.

    A bill can be kept as a correction (the latest one counts) or as that of another meter.
    """
    return [
        *(["replace"] if all(len(group) == 1 for group in waiting.existing) else []),
        "keep",
        *(["other_meter"] if waiting.kind == "bill" else []),
        "discard",
    ]


class Saved(NamedTuple):
    """The saved document, or the question to ask before saving it."""

    document: dict[str, Any] | None
    duplicate: dict[str, Any] | None


type EnergyBillsConfigEntry = ConfigEntry[EnergyBillsCoordinator]


class EnergyBillsCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Keep everything the entities and the card show."""

    config_entry: EnergyBillsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EnergyBillsConfigEntry) -> None:
        """Prepare storage and readers."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES),
        )
        self.storage = BillStorage(hass, entry.entry_id)
        self.last_answer: dict[str, Any] | None = None
        self.bills: list[Bill] = []
        self.telemetry = Telemetry()
        self.analytics: dict[str, Any] = {}
        self._reader = TelemetryReader(hass)
        self._requests = AiRequests()
        self._lock = asyncio.Lock()
        self._running: set[asyncio.Task[Any]] = set()
        self._cancellable: set[asyncio.Task[Any]] = set()
        self._closed = False
        self._pending: dict[str, Pending] = {}
        self._reading = False
        self._last_error = ""
        self._last_read_at: str | None = None
        self._last_read_file: str | None = None

    # --- Settings ---------------------------------------------------------

    @property
    def settings(self) -> dict[str, Any]:
        """Return the entry data and options."""
        return get_entry_config(self.config_entry)

    @property
    def watched_entities(self) -> set[str]:
        """Return the entities whose changes move the numbers at once."""
        settings = self.settings
        found = {
            settings[key]
            for key in (
                CONF_MARKET_PRICE_ENTITY,
                CONF_GAS_MARKET_PRICE_ENTITY,
                CONF_CLIMATE_ENTITY,
                CONF_SCHEDULE_ENTITY,
            )
        }
        found |= {b.get(CONF_MARKET_PRICE_ENTITY) for b in get_time_bands(self.config_entry)}
        return {entity_id for entity_id in found if entity_id}

    @property
    def can_read(self) -> bool:
        """Return True if the main model or its backup can be used."""
        return (
            build_client(self.hass, self.settings).ready
            or build_backup_client(self.hass, self.settings) is not None
        )

    @property
    def status(self) -> str:
        """Return what the reader of the bills is doing."""
        if self._reading:
            return STATUS_READING
        if not self.can_read:
            return STATUS_WAITING_FOR_KEY
        return STATUS_ERROR if self._last_error else STATUS_READY

    def _context(self, language: str | None) -> PromptContext:
        return PromptContext(
            country=self.hass.config.country,
            currency=self.hass.config.currency,
            language=language or self.hass.config.language,
            bands=[band[CONF_NAME] for band in get_time_bands(self.config_entry)],
        )

    # --- Numbers ----------------------------------------------------------

    async def _async_setup(self) -> None:
        await self.storage.async_load()

    async def _async_update_data(self) -> dict[str, Any]:
        """Read meters and prices, and compute everything again."""
        settings = self.settings
        stored = self.storage.bills
        self.telemetry = await self._reader.async_read(
            settings,
            get_time_bands(self.config_entry),
            next_cycle(stored, settings, dt_util.now().date())[:2],
            latest_kwh_per_m3(stored),
        )
        return self._compute()

    def _compute(self) -> dict[str, Any]:
        settings = self.settings
        stored = self.storage.bills
        kwh_per_m3 = latest_kwh_per_m3(stored)
        bands = get_time_bands(self.config_entry)
        self.bills = [with_gas_unit(b, settings[CONF_GAS_UNIT], kwh_per_m3) for b in stored]
        self.analytics = compute_analytics(
            self.bills,
            self.telemetry,
            settings,
            dt_util.now().date(),
            bands=[band[CONF_NAME] for band in bands],
            week=build_week(bands),
            fees=get_yearly_fees(self.config_entry),
            kwh_per_m3=kwh_per_m3,
        )
        client = build_client(self.hass, settings)
        backup = build_backup_client(self.hass, settings)
        return {
            "entry_id": self.config_entry.entry_id,
            "title": self.config_entry.title,
            "currency": self.hass.config.currency,
            "can_read": self.can_read,
            "provider": client.provider.id,
            "provider_name": client.display_name
            if client.provider.id == PROVIDER_AI_TASK
            else client.provider.name,
            "model": client.model,
            "backup_provider": settings[CONF_BACKUP_PROVIDER] if backup else None,
            "backup_model": backup.model if backup else None,
            "last_answer": self.last_answer,
            "status": self.status,
            "last_error": self._last_error,
            "last_read_at": self._last_read_at,
            "last_read_file": self._last_read_file,
            "archived_pdfs": sum(bill["has_pdf"] for bill in self.bills),
            "linked_entities": {
                key: settings[key]
                for key in (*METER_FIELDS, CONF_MARKET_PRICE_ENTITY, CONF_GAS_MARKET_PRICE_ENTITY)
            },
            "bands": [
                {CONF_NAME: band[CONF_NAME], CONF_PERIODS: band.get(CONF_PERIODS) or []}
                for band in bands
            ],
            "bills": self.bills,
            "offers": self.storage.offers,
            "evaluations": evaluate_offers(self.storage.offers, self.analytics),
            "comparison": self.storage.last_comparison,
            "analytics": self.analytics,
        }

    def _publish(self) -> None:
        """Show the stored data again, without reading the meters."""
        if not self._closed:
            self.async_set_updated_data(self._compute())

    def simulate(self, changes: Mapping[str, Any], offer_id: str | None) -> dict[str, Any]:
        """Return the year with other habits, for the present tariff and every offer."""
        offer = next((o for o in self.storage.offers if o["id"] == offer_id), None)
        return {
            "current": simulate(self.analytics, changes),
            "result": simulate(self.analytics, changes, offer=offer),
            "evaluations": evaluate_offers(self.storage.offers, self.analytics, changes),
        }

    def planner_data(self) -> dict[str, Any]:
        """Return the prices and the gas use that the solar planner starts from."""
        tariff, year = self.analytics["tariff"], self.analytics["rolling_12m"]
        rows: list[tuple[str, str | None, float | None, float | None]] = [
            (
                "current",
                None,
                (tariff["electricity"] or {}).get("variable"),
                (tariff["gas"] or {}).get("variable"),
            ),
            ("average_12m", None, year["electricity_price"], year["gas_price"]),
        ]
        names = {offer["id"]: offer["name"] for offer in self.storage.offers}
        rows += [
            (
                f"offer:{entry['offer_id']}",
                names[entry["offer_id"]],
                entry["result"]["electricity_price"],
                entry["result"]["gas_price"],
            )
            for entry in evaluate_offers(self.storage.offers, self.analytics)
            if entry["result"]
        ]
        gas_unit = self.analytics["gas_unit"]
        return {
            "prices": [
                {"id": key, "name": name, "electricity": electricity, "gas": gas}
                for key, name, electricity, gas in rows
                if electricity or gas
            ],
            "gas_12m": (
                year["gas_quantity"]
                if year["gas_months_covered"] >= 11
                else self.analytics["annual_forecast"]["gas_quantity"]
            )
            or None,
            "gas_unit": gas_unit,
            "gas_kwh_per_unit": 1.0 if gas_unit == "kWh" else self.analytics["kwh_per_m3"],
        }

    # --- Models -----------------------------------------------------------

    @asynccontextmanager
    async def _async_reading(self) -> AsyncIterator[None]:
        """Let one request at a time through, and show how it goes on the status sensor."""
        async with self._lock:
            self._reading, self._last_error = True, ""
            self._publish()
            try:
                yield
            except Exception as err:
                self._last_error = await async_error_text(self.hass, err)
                if isinstance(err, AiClientError):
                    self._ask_for_key(err)
                raise
            finally:
                self._reading = False
                self._publish()

    def _ask_for_key(self, err: AiClientError) -> None:
        """Ask for the first rejected key: Home Assistant shows one request at a time."""
        if err.rejected:
            self.config_entry.async_start_reauth(self.hass, data={"provider": err.rejected[0]})

    async def _async_ask[T](self, ask: Callable[[AiClient], Awaitable[T]]) -> T:
        """Ask the main model or its backup, and remember who answered."""
        settings = self.settings
        answer, used, error = await self._requests.async_ask(
            build_client(self.hass, settings), build_backup_client(self.hass, settings), ask
        )
        if error:
            self._ask_for_key(error)
        self.last_answer = {
            "provider": used.provider.id,
            "provider_name": used.provider.name,
            "model": used.model,
            "model_name": used.display_name,
            "from_backup": error is not None,
            "backup_reason": await async_error_text(self.hass, error) if error else None,
        }
        return answer

    async def async_close(self) -> None:
        """Stop what is running before the entry is loaded again or removed.

        A request to a model is interrupted. What is being written to disk is waited for.
        """
        self._closed = True
        for task in list(self._cancellable):
            task.cancel()
        if self._running:
            await asyncio.wait(self._running)
        self.storage.closed = True

    async def _async_run[T](self, work: Coroutine[Any, Any, T]) -> T:
        """Do something that saves, in a task that can be stopped when the entry is unloaded."""
        if self._closed:
            work.close()
            raise BillsError("interrupted")
        # Not started at once: it must be in both sets before it says that it is saving.
        task = self.hass.async_create_background_task(work, self.name, eager_start=False)
        self._running.add(task)
        self._cancellable.add(task)
        try:
            return await task
        except asyncio.CancelledError:
            if self._closed and task.cancelled():
                raise BillsError("interrupted") from None
            raise
        finally:
            self._running.discard(task)
            self._cancellable.discard(task)

    def _no_way_back(self) -> None:
        """From here the running task saves: it must not be stopped halfway."""
        self._cancellable.discard(asyncio.current_task())

    def _ask_first(
        self,
        kind: str,
        new: dict[str, Any],
        existing: Sequence[Sequence[dict[str, Any]]],
        pdf: bytes | None = None,
    ) -> Saved:
        """Keep a document that may already be there until the user decides."""
        while len(self._pending) >= MAX_PENDING:
            del self._pending[next(iter(self._pending))]
        token = secrets.token_urlsafe(12)
        self._pending[token] = waiting = Pending(kind, new, existing, pdf)
        question = {
            "token": token,
            "kind": kind,
            "new": new,
            "existing": existing[0][-1],
            "count": sum(len(group) for group in existing),
            "actions": _actions(waiting),
            # With more than one, `replace` and `keep` need the id of the bill of a meter.
            "meters": [group[-1] for group in existing],
        }
        return Saved(None, question)

    async def async_resolve(
        self, token: str, action: str, meter: str | None = None
    ) -> dict[str, Any] | None:
        """Do what the user decided about a document that may already be there.

        `meter` is the id of a bill in `meters`: that of the meter to replace or correct.
        """
        if (waiting := self._pending.get(token)) is None:
            raise BillsError("pending_not_found")
        groups = [g for g in waiting.existing if meter is None or g[-1]["id"] == meter]
        if action not in _actions(waiting) or (action in ("replace", "keep") and len(groups) != 1):
            raise BillsError("request_not_json")
        del self._pending[token]
        if action == "discard":
            return None

        async def save() -> dict[str, Any]:
            async with self._lock:
                self._no_way_back()
                document = waiting.document
                place = groups[0][-1]["id"] if action == "replace" else None
                if waiting.kind == "offer":
                    return await self.storage.async_save_offer(document, replace=place)
                if action == "other_meter":
                    # The names in use on those days: "" is the first meter, then 2, 3 and so on.
                    taken = {bill["meter"] for bill in self.storage.find_bills(document)}
                    names = ("", *map(str, range(2, len(taken) + 3)))
                    document = {**document, "meter": next(n for n in names if n not in taken)}
                else:
                    document = of_meter(document, groups[0])
                return await self.storage.async_save_bill(document, waiting.pdf, replace=place)

        saved = await self._async_run(save())
        await self.async_refresh()
        return saved

    async def async_read_bill(
        self, pdf: bytes, filename: str, *, language: str | None = None, replace: bool = False
    ) -> Saved:
        """Read a PDF and save bill and file, unless the bill may already be there."""
        return await self._async_bill_from_pdf(pdf, filename, language, None, replace)

    async def _async_bill_from_pdf(
        self, pdf: bytes, filename: str, language: str | None, bill_id: str | None, replace: bool
    ) -> Saved:
        async def read() -> Saved:
            async with self._async_reading():
                self._last_read_file = filename
                text, pages = await self.hass.async_add_executor_job(extract_text, pdf)
                _LOGGER.debug("Read %d characters from %d pages", len(text), pages)
                context = self._context(language)
                bill = await self._async_ask(
                    lambda client: client.async_read_bill(text, filename, context)
                )
                self._last_read_at = bill["parsed_at"]
                self._no_way_back()
                return await self._async_add_bill(bill, pdf, bill_id, replace)

        saved = await self._async_run(read())
        await self.async_refresh()
        return saved

    async def _async_add_bill(
        self, bill: Bill, pdf: bytes | None, bill_id: str | None, replace: bool
    ) -> Saved:
        """Save a bill in the place of `bill_id`, or as a new one if nothing is like it."""
        if bill_id:
            before = self.storage.get_bill(bill_id)
            meters = [[before]] if before else []
        else:
            meters = by_meter(self.storage.find_bills(bill), bill)
            if meters and (len(meters) > 1 or not replace):
                return self._ask_first("bill", bill, meters, pdf)
            # A settlement covers many bills: it replaces none, and counts instead of them.
            if meters and len(meters[0]) == 1:
                bill_id = meters[0][0]["id"]
        if meters:
            bill = of_meter(bill, meters[0])
        return Saved(await self.storage.async_save_bill(bill, pdf, replace=bill_id), None)

    async def async_import_bill(self, raw: dict[str, Any], pdf: bytes | None = None) -> Saved:
        """Save a bill that is already structured, unless it may already be there."""
        bill = normalize_bill(raw)

        async def save() -> Saved:
            async with self._lock:
                self._no_way_back()
                return await self._async_add_bill(bill, pdf, None, False)

        saved = await self._async_run(save())
        await self.async_refresh()
        return saved

    async def async_reread_bill(self, bill_id: str, language: str | None = None) -> Bill:
        """Read an archived PDF again. The bill keeps its place."""
        if (found := await self.storage.async_read_pdf(bill_id)) is None:
            raise BillsError("pdf_not_archived")
        saved = await self._async_bill_from_pdf(*found, language, bill_id, True)
        return saved.document

    async def async_reread_all(self, language: str | None = None) -> list[Bill]:
        """Read all the archived PDFs again, one after the other."""
        return [
            await self.async_reread_bill(bill["id"], language)
            for bill in self.storage.bills
            if bill["has_pdf"]
        ]

    async def async_delete_bill(self, bill_id: str) -> None:
        """Delete a bill and its PDF."""

        async def delete() -> bool:
            async with self._lock:
                self._no_way_back()
                return await self.storage.async_delete_bill(bill_id)

        if not await self._async_run(delete()):
            raise BillsError("bill_not_found")
        await self.async_refresh()

    # --- Offers -----------------------------------------------------------

    async def _async_add_offer(self, offer: dict[str, Any]) -> Saved:
        self._no_way_back()
        if old := self.storage.find_offer(offer):
            return self._ask_first("offer", offer, [[old]])
        return Saved(await self.storage.async_save_offer(offer), None)

    async def async_save_offer(self, raw: dict[str, Any]) -> Saved:
        """Save an offer typed by hand, unless there is one with the same name."""
        saved = await self._async_run(self._async_add_offer(normalize_offer(raw)))
        self._publish()
        return saved

    async def async_read_offer(self, text: str, source: str, language: str | None = None) -> Saved:
        """Read an offer from its text and save it, unless there is one with the same name."""

        async def read() -> Saved:
            async with self._async_reading():
                context = self._context(language)
                offer = await self._async_ask(
                    lambda client: client.async_read_offer(text, source, context)
                )
                return await self._async_add_offer(offer)

        return await self._async_run(read())

    async def async_read_offer_pdf(
        self, pdf: bytes, filename: str, language: str | None = None
    ) -> Saved:
        """Read an offer from its PDF and save it."""
        text, _ = await self.hass.async_add_executor_job(extract_text, pdf)
        return await self.async_read_offer(text, filename, language)

    async def async_delete_offer(self, offer_id: str) -> None:
        """Delete an offer."""

        async def delete() -> bool:
            self._no_way_back()
            return await self.storage.async_delete_offer(offer_id)

        if not await self._async_run(delete()):
            raise BillsError("offer_not_found")
        self._publish()

    async def async_compare_offers(
        self, wish: str, changes: Mapping[str, Any], language: str | None = None
    ) -> dict[str, Any]:
        """Let a model comment the offers, starting from costs already computed."""
        profile = self._comparison_profile(changes)

        async def compare() -> dict[str, Any]:
            async with self._async_reading():
                context = self._context(language)
                comparison = await self._async_ask(
                    lambda client: client.async_compare(profile, wish, context)
                )
                comparison["from_backup"] = bool((self.last_answer or {}).get("from_backup"))
                comparison["model_name"] = (self.last_answer or {}).get("model_name")
                self._no_way_back()
                await self.storage.async_save_comparison(comparison)
                return comparison

        return await self._async_run(compare())

    def _comparison_profile(self, changes: Mapping[str, Any]) -> dict[str, Any]:
        """Return only what helps to choose: no names, addresses or bill numbers."""
        analytics = self.analytics
        if (now := simulate(analytics, changes)) is None:
            raise BillsError("bills_needed")
        offers = {offer["id"]: offer for offer in self.storage.offers}
        candidates = [
            {
                "id": entry["offer_id"],
                "yearly_cost": entry["result"]["annual"],
                "electricity_price": entry["result"]["electricity_price"],
                "gas_price": entry["result"]["gas_price"],
                "cost_is_a_rough_estimate": entry["result"]["estimated"],
                "terms": {
                    k: v
                    for k, v in offers[entry["offer_id"]].items()
                    if k not in ("id", "source", "created_at")
                },
            }
            for entry in evaluate_offers(self.storage.offers, analytics, changes)
            if entry["result"]
        ]
        if not candidates:
            raise BillsError("offers_needed")
        profile, solar = analytics["profile"], analytics["solar_12m"]
        return {
            "currency": self.hass.config.currency,
            "gas_unit": analytics["gas_unit"],
            "home": {
                "electricity_kwh_year": now["annual"]["kwh"],
                "gas_year": now["annual"]["gas_quantity"],
                "band_shares": now["band_shares"],
                "solar": solar if solar["produced_kwh"] else None,
                "battery": profile["battery"] if profile["battery"]["charged_kwh"] else None,
                "main_appliances": [
                    {k: device[k] for k in ("name", "kwh", "shiftable")}
                    for device in profile["devices"][:6]
                ],
                "heating": {
                    "average_temperature_c": now["average_temperature_c"],
                    "slots": profile["heating"]["slots"],
                }
                if profile["heating"].get("source")
                else None,
                "market_prices": analytics["tariff"]["market"],
            },
            "current_tariff": {
                "id": "current",
                "yearly_cost": now["annual"],
                "electricity_price": now["electricity_price"],
                "gas_price": now["gas_price"],
                "conditions_expired": analytics["contract"]["expired"],
                "conditions_expire_on": analytics["contract"]["expiry_date"],
            },
            "offers": candidates,
        }
