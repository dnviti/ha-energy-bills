"""Bills and offers in Home Assistant's storage, and the archive of the PDFs."""

from __future__ import annotations

from collections.abc import Container
import contextlib
from datetime import date
import logging
from pathlib import Path
import shutil
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, PDF_DIR_NAME, STORAGE_VERSION
from .errors import BillsError
from .models import (
    MAX_BILL_AHEAD,
    Bill,
    bill_sort_key,
    check_dates,
    is_same_bill,
    normalize_bill,
    slugify_id,
)
from .offers import normalize_offer

_LOGGER = logging.getLogger(__name__)


def _free_id(wanted: str, taken: Container[str]) -> str:
    """Return the id, with a number if another document has it."""
    number, free = 2, wanted
    while free in taken:
        free, number = f"{wanted}_{number}", number + 1
    return free


class BillStorage:
    """Everything one config entry saves."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Prepare the files of an entry."""
        self._hass = hass
        self._bills_store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.bills", private=True
        )
        self._offers_store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.offers", private=True
        )
        self._pdf_dir = Path(hass.config.path(PDF_DIR_NAME)) / entry_id
        self._bills: dict[str, Bill] = {}
        self._unusable: list[Any] = []  # kept on disk as they are
        self._unusable_offers: list[Any] = []
        self._offers: dict[str, dict[str, Any]] = {}
        self._pdfs: set[str] = set()
        self.last_comparison: dict[str, Any] | None = None
        self.closed = False

    async def async_load(self) -> None:
        """Load bills, offers and the list of archived PDFs."""
        for raw in (await self._bills_store.async_load() or {}).get("bills", []):
            try:
                bill = normalize_bill(raw)
                check_dates(bill, date(2100, 1, 1))
            except BillsError as err:
                _LOGGER.warning("Leaving out a stored bill: %s", err.key)
                self._unusable.append(raw)
                continue
            self._bills[bill["id"]] = bill
        saved = await self._offers_store.async_load() or {}
        for raw in saved.get("offers", []):
            try:
                offer = normalize_offer(raw)
            except BillsError as err:
                _LOGGER.warning("Leaving out a stored offer: %s", err.key)
                self._unusable_offers.append(raw)
                continue
            self._offers[offer["id"]] = offer
        self.last_comparison = saved.get("last_comparison")
        self._pdfs = await self._hass.async_add_executor_job(
            lambda: {path.stem for path in self._pdf_dir.glob("*.pdf")}
        )

    def _check_open(self) -> None:
        """Refuse to write once a newer storage may have loaded the same files."""
        if self.closed:
            raise BillsError("interrupted")

    async def async_remove(self) -> None:
        """Delete everything, PDFs included."""
        await self._bills_store.async_remove()
        await self._offers_store.async_remove()
        await self._hass.async_add_executor_job(self._remove_pdfs)

    def _remove_pdfs(self) -> None:
        shutil.rmtree(self._pdf_dir, ignore_errors=True)
        with contextlib.suppress(OSError):  # the folder of another home may be there
            self._pdf_dir.parent.rmdir()

    # --- Bills ------------------------------------------------------------

    @property
    def bills(self) -> list[Bill]:
        """Return the bills in chronological order."""
        return [
            {**bill, "has_pdf": bill["id"] in self._pdfs}
            for bill in sorted(self._bills.values(), key=bill_sort_key)
        ]

    async def _async_save_bills(self) -> None:
        await self._bills_store.async_save(
            {"bills": [*sorted(self._bills.values(), key=bill_sort_key), *self._unusable]}
        )

    def _pdf_path(self, bill_id: str) -> Path:
        return self._pdf_dir / f"{slugify_id(bill_id)}.pdf"

    def find_bills(self, bill: Bill) -> list[Bill]:
        """Return the saved bills that this one may repeat, correct or settle."""
        return [
            saved
            for saved in sorted(self._bills.values(), key=bill_sort_key)
            if is_same_bill(saved, bill)
        ]

    def get_bill(self, bill_id: str) -> Bill | None:
        """Return a saved bill."""
        return self._bills.get(bill_id)

    async def async_save_bill(
        self, bill: Bill, pdf: bytes | None = None, *, replace: str | None = None
    ) -> Bill:
        """Add a bill and archive its PDF. With `replace` it takes the place of that bill."""
        self._check_open()
        check_dates(bill, dt_util.now().date() + MAX_BILL_AHEAD)
        bill_id = replace or _free_id(bill["id"], self._bills)
        bill = {**bill, "id": bill_id}
        if pdf:

            def write() -> None:
                self._pdf_dir.mkdir(parents=True, exist_ok=True)
                self._pdf_path(bill_id).write_bytes(pdf)

            await self._hass.async_add_executor_job(write)
            self._pdfs.add(bill_id)
        self._bills[bill_id] = bill
        await self._async_save_bills()
        return {**bill, "has_pdf": bill_id in self._pdfs}

    async def async_read_pdf(self, bill_id: str) -> tuple[bytes, str] | None:
        """Return an archived PDF and its original name."""
        if bill_id not in self._bills or bill_id not in self._pdfs:
            return None
        content = await self._hass.async_add_executor_job(self._pdf_path(bill_id).read_bytes)
        return content, self._bills[bill_id]["filename"] or f"{bill_id}.pdf"

    async def async_delete_bill(self, bill_id: str) -> bool:
        """Delete a bill and its PDF."""
        self._check_open()
        if self._bills.pop(bill_id, None) is None:
            return False
        self._pdfs.discard(bill_id)
        await self._hass.async_add_executor_job(
            lambda: self._pdf_path(bill_id).unlink(missing_ok=True)
        )
        await self._async_save_bills()
        return True

    # --- Offers -----------------------------------------------------------

    @property
    def offers(self) -> list[dict[str, Any]]:
        """Return the offers in the order they were added."""
        return sorted(self._offers.values(), key=lambda o: (o["created_at"], o["id"]))

    async def _async_save_offers(self) -> None:
        await self._offers_store.async_save(
            {
                "offers": [*self.offers, *self._unusable_offers],
                "last_comparison": self.last_comparison,
            }
        )

    def find_offer(self, offer: dict[str, Any]) -> dict[str, Any] | None:
        """Return the saved offer with the same supplier and name."""
        return self._offers.get(offer["id"])

    async def async_save_offer(
        self, offer: dict[str, Any], *, replace: str | None = None
    ) -> dict[str, Any]:
        """Add an offer. With `replace` it takes the place of that offer."""
        self._check_open()
        offer = {**offer, "id": replace or _free_id(offer["id"], self._offers)}
        self._offers[offer["id"]] = offer
        await self._async_save_offers()
        return offer

    async def async_delete_offer(self, offer_id: str) -> bool:
        """Delete an offer, and the comparison that recommended it."""
        self._check_open()
        if self._offers.pop(offer_id, None) is None:
            return False
        if (self.last_comparison or {}).get("winner_offer_id") == offer_id:
            self.last_comparison = None
        await self._async_save_offers()
        return True

    async def async_save_comparison(self, comparison: dict[str, Any]) -> None:
        """Keep the latest comparison."""
        self._check_open()
        self.last_comparison = comparison
        await self._async_save_offers()
