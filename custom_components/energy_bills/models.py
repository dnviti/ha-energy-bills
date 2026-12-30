"""Bills: parsing of values and one normal form for every supplier and country."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
import hashlib
import re
from typing import Any, Final

from .errors import BillsError
from .units import CUBIC_METERS, DEFAULT_KWH_PER_M3, KWH, gas_factor

OTHER_SERVICES: Final = ("water", "district_heating", "internet", "waste", "other")

MAX_ID_LENGTH: Final = 100
EARLIEST_BILL: Final = date(1990, 1, 1)
MIN_SUPPLY_CODE: Final = 6
MAX_BILL_DAYS: Final = 400
SMALL_OVERLAP: Final = 5  # days that two bills of one meter may share
MAX_BILL_AHEAD: Final = timedelta(days=400)

type Bill = dict[str, Any]


def parse_float(value: Any, default: float = 0.0) -> float:
    """Parse a number, also written as 1.084,35 or 1,084.35 with a currency or unit."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int | float):
        return float(value) if value == value else default  # noqa: PLR0124  NaN
    cleaned = re.sub(r"[^0-9,.\-]", "", str(value)).strip(".,")
    if "," in cleaned and "." in cleaned:
        thousands, decimal = (".", ",") if cleaned.rfind(",") > cleaned.rfind(".") else (",", ".")
        cleaned = cleaned.replace(thousands, "").replace(decimal, ".")
    elif cleaned.count(",") == 1:
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(",") > 1 or cleaned.count(".") > 1:
        cleaned = cleaned.replace(",", "").replace(".", "")
    try:
        return float(cleaned)
    except ValueError:
        return default


def parse_optional_float(value: Any) -> float | None:
    """Parse a number, or return None when there is none."""
    number = parse_float(value, float("nan"))
    return None if number != number else number  # noqa: PLR0124  NaN


def _optional(value: Any, digits: int) -> float | None:
    number = parse_optional_float(value)
    return None if number is None else round(number, digits)


def _money(value: Any) -> float:
    return round(parse_float(value), 2)


def parse_date(value: Any) -> str | None:
    """Return YYYY-MM-DD, or None when the date is missing or could mean two days."""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()[:10]
    text = str(value).strip()
    if match := re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:$|[T ])", text):
        year, month, day = map(int, match.groups())
    elif match := re.match(r"^(\d{1,2})([./-])(\d{1,2})\2(\d{4}|\d{2})\.?$", text):
        first, second, year = int(match[1]), int(match[3]), int(match[4])
        year += 2000 if year < 100 else 0
        if first > 12 or match[2] == ".":
            day, month = first, second
        elif second > 12 or first == second:
            month, day = first, second
        else:
            return None  # 04/12 is April in one country and December in another
    else:
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def month_count(start_iso: str, end_iso: str) -> int:
    """Return how many months a bill covers."""
    start, end = date.fromisoformat(start_iso), date.fromisoformat(end_iso)
    months = (end.year - start.year) * 12 + end.month - start.month
    if end.day >= start.day or (end.day >= 27 and start.day == 1):
        months += 1
    return max(1, months)


def slugify_id(text: str) -> str:
    """Return an identifier that is safe in a file name and in a URL. A long one is shortened."""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip()).strip("_") or "document"
    if len(slug) <= MAX_ID_LENGTH:
        return slug
    return f"{slug[: MAX_ID_LENGTH - 13]}_{_digest(text)}"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def document_id(readable: str, *identity: str) -> str:
    """Return a readable id made unique by what identifies the document, in any alphabet."""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", readable.casefold()).strip("_")[:40] or "document"
    return f"{slug}_{_digest('|'.join(part.strip().casefold() for part in identity))}"


def _quantities(raw: Any, digits: int = 3) -> dict[str, float]:
    """Return {name: quantity}, without empty names and values."""
    if not isinstance(raw, Mapping):
        return {}
    items = ((str(k).strip(), parse_optional_float(v)) for k, v in raw.items())
    return {name: round(value, digits) for name, value in items if name and value is not None}


def _monthly(raw: Any) -> dict[str, float]:
    return {
        month: value
        for month, value in sorted(_quantities(raw).items())
        if re.match(r"^\d{4}-(0[1-9]|1[0-2])$", month)
    }


def _supply(src: Mapping[str, Any]) -> str:
    code = re.sub(r"[^0-9a-z]", "", str(src.get("supply_code") or "").casefold())
    return _digest(code) if len(code) >= MIN_SUPPLY_CODE else str(src.get("supply") or "")


def _common(src: Mapping[str, Any]) -> dict[str, Any]:
    """Return the fields that electricity and gas share. Prices are per unit of the bill."""
    return {
        "total": _money(src.get("total")),
        "consumption_cost": _money(src.get("consumption_cost")),
        "fixed_cost": _money(src.get("fixed_cost")),
        "supplier_fixed_cost": _optional(src.get("supplier_fixed_cost"), 2),
        "adjustments": _money(src.get("adjustments")),
        "taxes": _money(src.get("taxes")),
        "vat_percent": _optional(src.get("vat_percent"), 2),
        "consumption_price": _optional(src.get("consumption_price"), 6),
        "energy_price": _optional(src.get("energy_price"), 6),
        "market_price_average": _optional(src.get("market_price_average"), 6),
        "market_spread": _optional(src.get("market_spread"), 6),
        # Only a hash of the code of the supply is kept: enough to tell two meters apart.
        "supply": _supply(src),
        "offer_name": str(src.get("offer_name") or "").strip(),
        "offer_expiry": parse_date(src.get("offer_expiry")),
    }


def _unit_price(total: float, quantity: float) -> float | None:
    return round(total / quantity, 6) if quantity > 0 and total > 0 else None


def _normalize_electricity(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, Mapping) else {}
    bands = {name: kwh for name, kwh in _quantities(src.get("bands")).items() if kwh > 0}
    kwh = round(parse_float(src.get("kwh")), 2)
    if kwh <= 0 and bands:
        kwh = round(sum(bands.values()), 2)
    record = _common(src)
    return {
        **record,
        "kwh": kwh,
        "bands": bands,
        "capacity_cost": _money(src.get("capacity_cost")),
        "loss_percent": _optional(src.get("loss_percent"), 2),
        "all_in_price": _unit_price(record["total"], kwh),
        "monthly_kwh": _monthly(src.get("monthly_kwh")),
    }


def _normalize_gas(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, Mapping) else {}
    record = _common(src)
    quantity = round(parse_float(src.get("quantity")), 2)
    conversion = _optional(src.get("kwh_per_m3"), 4)
    if conversion is not None and not 5 <= conversion <= 20:
        conversion = None  # not a calorific value: natural gas is between 8 and 13
    unit = str(src.get("unit") or CUBIC_METERS).strip()
    if quantity:
        gas_factor(unit, KWH, DEFAULT_KWH_PER_M3)  # refuses a unit nobody can convert
    return {
        **record,
        "quantity": quantity,
        "unit": unit,
        "kwh_per_m3": conversion,
        "estimated_quantity": round(parse_float(src.get("estimated_quantity")), 2),
        "all_in_price": _unit_price(record["total"], quantity),
        "monthly_quantity": _monthly(src.get("monthly_quantity")),
    }


def _normalize_services(raw: Any) -> list[dict[str, Any]]:
    """Return the other services of a bill: water, district heating, internet and so on."""
    out = []
    for item in raw if isinstance(raw, list) else ():
        if not isinstance(item, Mapping) or not (total := _money(item.get("total"))):
            continue
        kind = str(item.get("type") or "").strip().lower()
        out.append(
            {
                "type": kind if kind in OTHER_SERVICES else "other",
                "name": str(item.get("name") or "").strip(),
                "total": total,
                "quantity": _optional(item.get("quantity"), 3),
                "unit": str(item.get("unit") or "").strip(),
            }
        )
    return out


def _normalize_fees(raw: Any) -> list[dict[str, Any]]:
    return [
        {"name": str(item.get("name") or "").strip(), "amount": amount}
        for item in (raw if isinstance(raw, list) else ())
        if isinstance(item, Mapping) and (amount := _money(item.get("amount")))
    ]


def normalize_bill(raw: Mapping[str, Any], *, default_source: str = "import") -> Bill:
    """Check a bill read by a model, imported or loaded, and return its normal form."""
    if not isinstance(raw, Mapping):
        raise BillsError("bill_not_an_object")

    issue_date = parse_date(raw.get("issue_date"))
    start = parse_date(raw.get("period_start")) or parse_date(raw.get("period_end")) or issue_date
    if not start:
        raise BillsError("bill_without_dates")
    end = parse_date(raw.get("period_end")) or start
    if end < start:
        start, end = end, start

    electricity = _normalize_electricity(raw.get("electricity"))
    gas = _normalize_gas(raw.get("gas"))
    fees = _normalize_fees(raw.get("fees"))
    services = _normalize_services(raw.get("other_services"))
    other = _money(raw.get("other_charges"))
    fees_total = round(sum(fee["amount"] for fee in fees), 2)
    services_total = round(sum(item["total"] for item in services), 2)
    energy_parts = round(electricity["total"] + gas["total"] + fees_total + other, 2)
    parts = round(energy_parts + services_total, 2)

    total = _money(raw.get("total"))
    if total == 0 or (total < 0 < parts):
        total = parts
    if total == 0 and electricity["kwh"] <= 0 and gas["quantity"] <= 0:
        raise BillsError("bill_without_amounts")

    invoice_number = str(raw.get("invoice_number") or "").strip()
    supplier = str(raw.get("supplier") or "").strip()
    bill = {
        "id": "",
        "invoice_number": invoice_number,
        "supplier": supplier,
        "currency": str(raw.get("currency") or "").strip().upper() or None,
        "issue_date": issue_date,
        "due_date": parse_date(raw.get("due_date")),
        "period_start": start,
        "period_end": end,
        "billing_months": max(0, int(parse_float(raw.get("billing_months"))))
        or month_count(start, end),
        "meter": str(raw.get("meter") or ""),  # given when the user says it is another one
        "total": total,
        # Without water, internet and the like: only this enters the forecasts.
        "energy_total": round(total - services_total, 2),
        "parts_difference": round(total - parts, 2) if parts else 0.0,
        "electricity": electricity,
        "gas": gas,
        "fees": fees,
        "fees_total": fees_total,
        "other_charges": other,
        "other_services": services,
        "other_services_total": services_total,
        "filename": str(raw.get("filename") or "").strip(),
        "source": str(raw.get("source") or default_source).strip(),
        "parsed_at": str(raw.get("parsed_at") or "").strip(),
        "notes": str(raw.get("notes") or "").strip(),
    }
    if raw.get("id"):
        bill["id"] = slugify_id(str(raw["id"]))
    elif invoice_number:
        bill["id"] = document_id(f"inv_{invoice_number}", invoice_number, supplier)
    else:
        bill["id"] = document_id(f"{start}_{end}", start, end, supplier, *bill_services(bill))
    return bill


def bill_sort_key(bill: Bill) -> tuple[str, str, str]:
    """Return the key of the chronological order."""
    return bill["period_start"], bill["issue_date"] or "", bill["id"]


def has_energy(bill: Bill) -> bool:
    """Return True if the bill has electricity or gas, not only other services."""
    electricity, gas = bill["electricity"], bill["gas"]
    return bool(electricity["total"] or electricity["kwh"] or gas["total"] or gas["quantity"])


def bill_services(bill: Bill) -> tuple[str, ...]:
    """Return what a bill charges."""
    electricity, gas = bill["electricity"], bill["gas"]
    return (
        *(("electricity",) if electricity["total"] or electricity["kwh"] else ()),
        *(("gas",) if gas["total"] or gas["quantity"] else ()),
        *sorted({item["type"] for item in bill["other_services"]}),
    )


def overlap_days(one: Bill, other: Bill) -> int:
    """Return how many days two bills share."""
    start = max(one["period_start"], other["period_start"])
    end = min(one["period_end"], other["period_end"])
    return max(0, (date.fromisoformat(end) - date.fromisoformat(start)).days + 1)


def bill_days(bill: Bill) -> int:
    """Return how many days a bill covers."""
    return overlap_days(bill, bill)


def is_other_meter(one: Bill, other: Bill, service: str) -> bool:
    """Return True only if something says so: the user, or two different supply codes."""
    return one["meter"] != other["meter"] or has_other_code(one, other, service)


def has_other_code(one: Bill, other: Bill, service: str) -> bool:
    """Return True if the bills print different supply codes."""
    codes = one[service]["supply"], other[service]["supply"]
    return all(codes) and codes[0] != codes[1]


def is_same_bill(one: Bill, other: Bill) -> bool:
    """Return True if the user has to say how two bills go together.

    They may be the same document, a correction, a yearly settlement or another meter. Only the
    supply codes tell: nobody has said yet to which meter the new bill belongs.
    """
    numbers = one["invoice_number"].casefold(), other["invoice_number"].casefold()
    if one["id"] == other["id"] or (
        all(numbers) and numbers[0] == numbers[1] and one["period_start"] == other["period_start"]
    ):
        return True
    # Where one meter follows another the last days may be on both bills.
    if overlap_days(one, other) <= min(SMALL_OVERLAP, bill_days(one) - 1, bill_days(other) - 1):
        return False
    first, second = bill_services(one), bill_services(other)
    shared = [
        service for service in ("electricity", "gas") if service in first and service in second
    ]
    if shared:
        return any(not has_other_code(one, other, service) for service in shared)
    return first == second and one["supplier"].casefold() == other["supplier"].casefold()


def by_meter(bills: Sequence[Bill], new: Bill) -> list[list[Bill]]:
    """Group the bills that a new one may correct: one group for each meter."""
    services = [s for s in ("electricity", "gas") if s in bill_services(new)]
    groups: list[list[Bill]] = []
    for bill in bills:

        def fits(group: list[Bill], bill: Bill = bill) -> bool:
            return not any(
                other["meter"] != bill["meter"]
                or any(has_other_code(other, bill, service) for service in services)
                for other in group
            )

        if group := next((group for group in groups if fits(group)), None):
            group.append(bill)
        else:
            groups.append([bill])
    return groups


def of_meter(bill: Bill, others: Sequence[Bill]) -> Bill:
    """Return the bill as one of the meter of other bills."""
    out = {**bill, "meter": others[-1]["meter"]}
    for service in ("electricity", "gas"):
        if service in bill_services(bill) and not bill[service]["supply"]:
            code = next((o[service]["supply"] for o in others if o[service]["supply"]), "")
            out[service] = {**bill[service], "supply": code}
    return out


def check_dates(bill: Bill, latest: date) -> None:
    """Refuse periods that no bill has: they come from a date read wrongly."""
    start, end = date.fromisoformat(bill["period_start"]), date.fromisoformat(bill["period_end"])
    if start < EARLIEST_BILL or end > latest or (end - start).days > MAX_BILL_DAYS:
        raise BillsError("bill_dates_unlikely", start=bill["period_start"], end=bill["period_end"])


def latest_kwh_per_m3(bills: list[Bill]) -> float:
    """Return the conversion printed on the latest gas bill, or a typical one."""
    for bill in sorted(bills, key=bill_sort_key, reverse=True):
        if bill["gas"]["kwh_per_m3"]:
            return bill["gas"]["kwh_per_m3"]
    return DEFAULT_KWH_PER_M3


def with_gas_unit(bill: Bill, unit: str, fallback_kwh_per_m3: float) -> Bill:
    """Return the bill with quantities and prices of gas in the given unit."""
    gas = bill["gas"]
    if not gas["quantity"] or gas["unit"] == unit:
        return {**bill, "gas": {**gas, "unit": unit}}
    factor = gas_factor(gas["unit"], unit, gas["kwh_per_m3"] or fallback_kwh_per_m3)
    quantity = round(gas["quantity"] * factor, 2)
    prices = {
        key: None if gas[key] is None else round(gas[key] / factor, 6)
        for key in (
            "consumption_price",
            "energy_price",
            "market_price_average",
            "market_spread",
        )
    }
    return {
        **bill,
        "gas": {
            **gas,
            **prices,
            "unit": unit,
            "quantity": quantity,
            "estimated_quantity": round(gas["estimated_quantity"] * factor, 2),
            "all_in_price": _unit_price(gas["total"], quantity),
            "monthly_quantity": {
                month: round(value * factor, 3) for month, value in gas["monthly_quantity"].items()
            },
            "printed_quantity": gas["quantity"],
            "printed_unit": gas["unit"],
        },
    }
