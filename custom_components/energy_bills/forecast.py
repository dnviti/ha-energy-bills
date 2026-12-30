"""Averages, comparisons and forecasts, computed from the bills and from the meters."""

from __future__ import annotations

import calendar
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import groupby
from math import log
from statistics import fmean
from typing import Any, Final

from .bands import WeekGrid
from .const import BILLING_CYCLE_AUTO, BILLING_CYCLES
from .models import (
    SMALL_OVERLAP,
    Bill,
    bill_days,
    bill_sort_key,
    has_energy,
    is_other_meter,
    overlap_days,
)
from .units import CUBIC_METERS, DEFAULT_KWH_PER_M3, KWH

EXPIRING_SOON_DAYS: Final = 60
# Gas a home uses in a month for hot water and cooking when the bills do not show a summer yet.
DEFAULT_BASE_GAS_M3: Final = 7.5
# Shares used only when the bill does not separate the supplier's part from the regulated one.
DEFAULT_NETWORK_SHARE: Final = {"electricity": 0.30, "gas": 0.39}
DEFAULT_NETWORK_FIXED_SHARE: Final = {"electricity": 0.55, "gas": 0.42}
SAME_SEASON_DAYS: Final = 10  # how far two periods may be and still be the same season
_QUANTITY: Final = {"electricity": "kwh", "gas": "quantity"}
LATE_BILL_DAYS: Final = 62  # how late the bill of a meter in use may be


@dataclass(frozen=True, slots=True, kw_only=True)
class Telemetry:
    """What the meters and the price sensors of Home Assistant say."""

    meter_kwh: float | None = None  # from the start of the billing cycle in progress
    meter_gas: float | None = None
    market_price: float | None = None  # mean of the last 30 days, if there is one
    market_price_now: float | None = None
    market_price_is_average: bool = True
    gas_market_price: float | None = None
    gas_market_price_is_average: bool = True
    unreadable_prices: Sequence[str] = ()  # sensors with a unit nobody can convert
    band_market_prices: Mapping[str, float] = field(default_factory=dict)
    band_contract_prices: Mapping[str, float] = field(default_factory=dict)
    current_band: str | None = None
    solar_kwh: float | None = None  # these five cover the last 12 months, or what is there
    exported_kwh: float | None = None
    imported_kwh: float | None = None
    battery_charged_kwh: float | None = None
    battery_discharged_kwh: float | None = None
    months_covered: int = 0
    monthly_solar: Mapping[int, float] = field(default_factory=dict)  # by calendar month
    monthly_export: Mapping[int, float] = field(default_factory=dict)
    band_kwh: Mapping[str, float] = field(default_factory=dict)
    hourly: Sequence[Mapping[str, Any]] = ()
    devices: Sequence[Mapping[str, Any]] = ()
    heating: Mapping[str, Any] = field(default_factory=dict)


def add_months(day: date, months: int) -> date:
    """Move a date by calendar months, keeping it inside the month."""
    total = day.year * 12 + day.month - 1 + months
    year, month = divmod(total, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def _start(bill: Bill) -> date:
    return date.fromisoformat(bill["period_start"])


def _end(bill: Bill) -> date:
    return date.fromisoformat(bill["period_end"])


def _days_in(month: date) -> int:
    return calendar.monthrange(month.year, month.month)[1]


def _months_in(start: date, end: date) -> list[tuple[date, int]]:
    """Return (first day of the month, covered days) for every month touched by the period."""
    out = []
    month = start.replace(day=1)
    while month <= end:
        following = add_months(month, 1)
        days = (min(end, following - timedelta(days=1)) - max(start, month)).days + 1
        out.append((month, days))
        month = following
    return out


def _month_shares(start: date, end: date) -> list[tuple[int, float]]:
    """Return (calendar month, covered part of it) for every month touched by the period."""
    return [(month.month, days / _days_in(month)) for month, days in _months_in(start, end)]


def cycle_months(bills: Sequence[Bill], config: Mapping[str, Any]) -> int:
    """Return the length of the billing cycle: the chosen one, or that of the latest bill."""
    chosen = config.get("billing_cycle") or BILLING_CYCLE_AUTO
    if chosen != BILLING_CYCLE_AUTO:
        return int(chosen)
    latest = max((b for b in bills if has_energy(b)), key=bill_sort_key, default=None)
    length = latest["billing_months"] if latest else 1
    return min(BILLING_CYCLES, key=lambda cycle: abs(cycle - length))


def next_cycle(
    bills: Sequence[Bill], config: Mapping[str, Any], today: date
) -> tuple[date, date, int]:
    """Return start, end and elapsed days of the first cycle without a bill."""
    ends = [_end(b) for b in bills if has_energy(b)]
    start = max(ends) + timedelta(days=1) if ends else today.replace(day=1)
    end = add_months(start, cycle_months(bills, config)) - timedelta(days=1)
    elapsed = min(max((today - start).days + 1, 0), (end - start).days + 1)
    return start, end, elapsed


def expected_fees(start: date, end: date, fees: Sequence[Mapping[str, Any]]) -> float:
    """Return the part of the yearly fees charged in a period.

    A fee without months is spread over the whole year. Otherwise every month of payment
    belongs to the cycle that contains its first day, so that it counts once.
    """
    starting = [month.month for month, _ in _months_in(start, end) if month >= start]
    year = sum(share for _, share in _month_shares(start, end)) / 12
    total = 0.0
    for fee in fees:
        due = {int(month) for month in fee.get("months") or ()}
        part = sum(month in due for month in starting) / len(due) if due else year
        total += float(fee["amount"]) * part
    return round(total, 2)


def _month_weights(bill: Bill, printed: Mapping[str, float]) -> list[tuple[date, int, float]]:
    """Return month, covered days and part of the bill that belongs to each month."""
    spans = _months_in(_start(bill), _end(bill))
    days = sum(covered for _, covered in spans)
    inside = sum(printed.get(f"{month:%Y-%m}", 0.0) for month, _ in spans)
    return [
        (
            month,
            covered,
            printed.get(f"{month:%Y-%m}", 0.0) / inside if inside > 0 else covered / days,
        )
        for month, covered in spans
    ]


def _by_month(bills: Sequence[Bill]) -> list[dict[str, Any]]:
    """Spread the bills over calendar months, with the printed monthly quantities if any."""
    names = ("electricity", "gas", "fees", "other", "total", "kwh", "gas_quantity")
    rows: dict[date, dict[str, Any]] = {}
    for bill in bills:
        electricity, gas = bill["electricity"], bill["gas"]
        for (month, covered, power), (_, _, heat) in zip(
            _month_weights(bill, electricity["monthly_kwh"]),
            _month_weights(bill, gas["monthly_quantity"]),
            strict=True,
        ):
            row = rows.setdefault(month, dict.fromkeys(names, 0.0))
            by_day = covered / ((_end(bill) - _start(bill)).days + 1)
            row["electricity"] += electricity["total"] * power
            row["gas"] += gas["total"] * heat
            row["fees"] += bill["fees_total"] * by_day
            row["other"] += bill["other_charges"] * by_day
            row["kwh"] += electricity["kwh"] * power
            row["gas_quantity"] += gas["quantity"] * heat
    out = []
    for month in sorted(rows):
        row = rows[month]
        row["total"] = row["electricity"] + row["gas"] + row["fees"] + row["other"]
        out.append(
            {
                "month": f"{month:%Y-%m}",
                **{k: round(v, 1 if k in ("kwh", "gas_quantity") else 2) for k, v in row.items()},
                "electricity_price": _ratio(row["electricity"], row["kwh"]),
                "gas_price": _ratio(row["gas"], row["gas_quantity"]),
            }
        )
    return out


def _ratio(cost: float, quantity: float, digits: int = 4) -> float | None:
    return round(cost / quantity, digits) if cost > 0 and quantity > 0 else None


def _percent(part: float, whole: float) -> float:
    return round(part / whole * 100, 1) if whole > 0 else 0.0


# --- Tariffs in force -----------------------------------------------------


def _rate(option: float | None, printed: float | None) -> float:
    """Return a percentage as a fraction: the option wins over the bill."""
    value = option if option is not None else printed
    return max(0.0, value or 0.0) / 100


def _split_network(
    service: str,
    record: Mapping[str, Any],
    variable: float,
    fixed_monthly: float,
    gross: float,
    months: int,
    vat: float,
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Separate what stays the same when the supplier changes from the supplier's own part.

    What the user typed wins, then what the bill prints. The rest is guessed, and said so.
    """
    typed, typed_monthly = (
        config.get(f"{service}_network"),
        config.get(f"{service}_network_monthly"),
    )
    average, spread = record["market_price_average"], record["market_spread"]
    known = True
    if typed is not None:
        network = typed * (1 + vat)
    elif record["energy_price"]:
        network = max(variable - record["energy_price"] * gross, 0.0)
    elif average:
        network = max(variable - (average + (spread or 0.0)) * gross, 0.0)
        known = spread is not None
    else:
        network, known = variable * DEFAULT_NETWORK_SHARE[service], False
    if typed_monthly is not None:
        fixed = typed_monthly * (1 + vat)
    elif record["supplier_fixed_cost"] is not None:
        fixed = max(0.0, fixed_monthly - record["supplier_fixed_cost"] * (1 + vat) / months)
    else:
        fixed, known = fixed_monthly * DEFAULT_NETWORK_FIXED_SHARE[service], False
    if record["vat_percent"] is None and config.get(f"{service}_vat") is None:
        known = False
    return {
        "network_variable": round(network, 5),
        "network_fixed_monthly": round(fixed, 2),
        "network_estimated": not known,
    }


def _variable_price(
    record: Mapping[str, Any], on_bill: float, live_price: float | None, gross: float
) -> float:
    """Return the price of one more unit now.

    When the tariff follows the market, a change there reaches the bill with losses and VAT.
    """
    average = record["market_price_average"]
    if live_price is None or not average:
        return on_bill
    return max(0.0, on_bill + (live_price - average) * gross)


def _electricity_tariff(
    bill: Bill, live_price: float | None, config: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the price of one more kWh and the fixed cost of one month, taxes included."""
    record, months = bill["electricity"], bill["billing_months"]
    vat = _rate(config.get("electricity_vat"), record["vat_percent"])
    losses = _rate(config.get("grid_losses"), record["loss_percent"])
    gross = (1 + vat) * (1 + losses)
    fixed = min((record["fixed_cost"] + record["capacity_cost"]) * (1 + vat), record["total"])
    on_bill = max(0.0, record["total"] - fixed - record["adjustments"]) / record["kwh"]
    average = record["market_price_average"]
    return {
        "variable": round(_variable_price(record, on_bill, live_price, gross), 5),
        "variable_on_bill": round(on_bill, 5),
        "monthly_use": round(record["kwh"] / months, 3),
        "fixed_monthly": round(fixed / months, 2),
        "vat": vat,
        "losses": losses,
        "market_price_on_bill": average,
        "reference_market_price": live_price if live_price is not None else average,
        **_split_network(
            "electricity", record, on_bill, fixed / months, gross, months, vat, config
        ),
    }


def _gas_tariff(
    bills: Sequence[Bill], live_price: float | None, config: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the price of one more unit of gas and the fixed cost of one month."""
    latest = bills[-1]
    # A summer bill with little gas would give a wrong price per unit.
    enough = 0.2 * fmean(b["gas"]["quantity"] for b in bills)
    bill = next(b for b in reversed(bills) if b["gas"]["quantity"] >= enough)
    record, months = bill["gas"], bill["billing_months"]
    vat = _rate(config.get("gas_vat"), record["vat_percent"])
    fixed = min(record["fixed_cost"] * (1 + vat), record["total"])
    on_bill = max(0.0, record["total"] - fixed - record["adjustments"]) / record["quantity"]
    newer, older = latest["gas"]["consumption_price"], record["consumption_price"]
    if latest is not bill and newer and older:
        on_bill *= min(max(newer / older, 0.5), 1.8)
    average = record["market_price_average"]
    return {
        "variable": round(_variable_price(record, on_bill, live_price, 1 + vat), 5),
        "variable_on_bill": round(on_bill, 5),
        "monthly_use": round(record["quantity"] / months, 3),
        "fixed_monthly": round(fixed / months, 2),
        "vat": vat,
        "market_price_on_bill": average,
        "reference_market_price": live_price if live_price is not None else average,
        **_split_network("gas", record, on_bill, fixed / months, 1 + vat, months, vat, config),
    }


def _combine(tariffs: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the tariff of the whole home: fixed costs add up, prices are averaged by use.

    The use is that of the bill each price comes from: two bills with the same dates then give
    the same result, whichever meter they are put with.
    """
    if not tariffs:
        return None
    if len(tariffs) == 1:
        return tariffs[0]
    weights = [tariff["monthly_use"] for tariff in tariffs]
    out: dict[str, Any] = {}
    for name in tariffs[0]:
        values = [tariff[name] for tariff in tariffs]
        if name == "network_estimated":
            out[name] = any(values)
        elif name in ("monthly_use", "fixed_monthly", "network_fixed_monthly"):
            out[name] = round(sum(values), 2)
        elif any(value is None for value in values):
            out[name] = None
        else:
            out[name] = round(
                sum(v * w for v, w in zip(values, weights, strict=True)) / sum(weights), 5
            )
    return out


# --- Supplies -------------------------------------------------------------


def _price_distance(one: Bill, other: Bill, service: str) -> float:
    """Return how far apart the prices per unit and the fixed costs of two bills are."""

    def costs(bill: Bill) -> tuple[float, float]:
        record = bill[service]
        variable = max(record["total"] - record["fixed_cost"], 0.0) / record[_QUANTITY[service]]
        return variable + 0.01, record["fixed_cost"] / bill["billing_months"] + 1

    return sum(abs(log(a / b)) for a, b in zip(costs(one), costs(other), strict=True))


def _supplies(bills: Sequence[Bill], service: str) -> list[list[Bill]]:
    """Group the bills of a service by meter.

    Bills of one meter follow each other, also when the supplier or the meter changes. Two
    meters are in use together only if the bills or the user say so. A meter without recent
    bills is no longer in use.
    """
    quantity = _QUANTITY[service]

    # Dates of issue, ids and the names of the meters depend on who bills or uploads first:
    # what is on the bill decides, so that the same bills always give the same groups.
    def content(bill: Bill) -> tuple[str, str, str, float, float]:
        record = bill[service]
        return (
            bill["period_start"],
            bill["period_end"],
            record["supply"],
            record[quantity],
            record["total"],
        )

    used = sorted((b for b in bills if b[service][quantity] > 0), key=content)
    latest_use = {b[service]["supply"]: b["period_start"] for b in used}
    groups: list[list[Bill]] = []

    def fits(group: list[Bill], bill: Bill) -> bool:
        last, code = group[-1][service]["supply"], bill[service]["supply"]
        if last and code and last != code and latest_use[last] > bill["period_start"]:
            return False  # that meter goes on
        return not any(
            overlap_days(b, bill) > SMALL_OVERLAP and is_other_meter(b, bill, service)
            for b in group
        )

    def closeness(group: list[Bill], bill: Bill) -> tuple[bool, bool, bool, bool, float, bool]:
        last = group[-1]
        code = bill[service]["supply"]
        return (
            bool(code) and last[service]["supply"] == code,
            overlap_days(last, bill) <= SMALL_OVERLAP,
            (_start(bill) - _end(last)).days <= LATE_BILL_DAYS,
            last["supplier"] == bill["supplier"],
            -_price_distance(last, bill, service),
            last["meter"] == bill["meter"],
        )

    for bill in used:
        if possible := [group for group in groups if fits(group, bill)]:
            max(possible, key=lambda group: closeness(group, bill)).append(bill)
        else:
            groups.append([bill])
    for group in groups:
        # The last one gives the tariff: never a bill that only corrects others.
        group.sort(
            key=lambda b: (not b.get("is_difference"), b["period_end"], b["issue_date"] or "")
        )
    newest = max((_end(group[-1]) for group in groups), default=None)
    return [
        group
        for group in groups
        if (newest - _end(group[-1])).days <= bill_days(group[-1]) + LATE_BILL_DAYS
    ]


# --- Corrections and settlements ------------------------------------------


def _issued(bill: Bill) -> tuple[str, str, str]:
    # Without a date of issue, a bill is as new as its upload.
    day = bill["issue_date"] or bill["parsed_at"][:10] or bill["period_end"]
    return day, bill["parsed_at"], bill["id"]


def _corrected_by(bill: Bill, newer: Sequence[Bill], service: str) -> bool:
    """Return True if later bills of the same meter cover most of the days of a bill."""
    covered = sum(
        overlap_days(bill, other)
        for other in newer
        if not other.get("is_difference") and not is_other_meter(bill, other, service)
    )
    return covered >= bill_days(bill) / 2


def _is_difference(bill: Bill, older: Sequence[Bill], service: str) -> bool:
    """Return True for a settlement that bills only what the bills before it left out."""
    quantity = _QUANTITY[service]
    settled = [
        (other, overlap_days(bill, other))
        for other in older
        if overlap_days(bill, other) >= bill_days(other) / 2
        and not is_other_meter(bill, other, service)
    ]
    if len(settled) < 2 or sum(days for _, days in settled) < bill_days(bill) / 2:
        return False
    before = sum(other[service][quantity] * days / bill_days(other) for other, days in settled)
    return bill[service][quantity] < before / 2


def _without(bill: Bill, service: str) -> Bill:
    """Return the bill without a service that a later bill corrects."""
    record = bill[service]
    empty = {**record, "total": 0.0, _QUANTITY[service]: 0.0}
    if service == "electricity":
        empty["bands"] = {}
    return {
        **bill,
        service: empty,
        "energy_total": round(bill["energy_total"] - record["total"], 2),
    }


def bills_that_count(bills: Sequence[Bill]) -> tuple[list[Bill], list[str]]:
    """Return the bills without what later ones correct, and the ids left out completely.

    A day of one meter counts once, with the bill issued last.
    """
    current = {bill["id"]: bill for bill in bills}
    for service, quantity in _QUANTITY.items():
        order = sorted((b for b in current.values() if b[service][quantity] > 0), key=_issued)
        order = [
            {**bill, "is_difference": True}
            if _is_difference(bill, order[:index], service)
            else bill
            for index, bill in enumerate(order)
        ]
        for index, bill in enumerate(order):
            corrected = _corrected_by(bill, order[index + 1 :], service)
            current[bill["id"]] = _without(bill, service) if corrected else bill
    replaced = [b["id"] for b in bills if has_energy(b) and not has_energy(current[b["id"]])]
    for bill_id in replaced:
        bill = current[bill_id]
        current[bill_id] = {
            **bill,
            "energy_total": 0.0,
            "fees": [],
            "fees_total": 0.0,
            "other_charges": 0.0,
        }
    return [current[bill["id"]] for bill in bills], replaced


# --- Time-of-use bands ----------------------------------------------------


def _shares(quantities: Mapping[str, float], names: Sequence[str]) -> dict[str, float] | None:
    total = sum(max(0.0, quantities.get(name, 0.0)) for name in names)
    if total <= 0:
        return None
    return {name: round(max(0.0, quantities.get(name, 0.0)) / total, 4) for name in names}


def band_names(bills: Sequence[Bill], configured: Sequence[str]) -> list[str]:
    """Return the configured bands, or those printed on the latest bills."""
    if configured:
        return list(configured)
    for bill in reversed(bills):
        if len(bill["electricity"]["bands"]) > 1:
            return list(bill["electricity"]["bands"])
    return []


def _band_shares(
    bills: Sequence[Bill], names: Sequence[str], week: WeekGrid, telemetry: Telemetry
) -> dict[str, Any]:
    """Return how the kWh are split among the bands, from the best source there is."""
    metered = {name: telemetry.band_kwh.get(name, 0.0) for name in names}
    if sum(metered.values()) > 50 and (shares := _shares(metered, names)):
        return {"shares": shares, "kwh": metered, "source": "meters"}
    billed = {
        name: round(sum(b["electricity"]["bands"].get(name, 0.0) for b in bills[-6:]), 1)
        for name in names
    }
    if shares := _shares(billed, names):
        return {"shares": shares, "kwh": billed, "source": "bills"}
    hours = {name: float(sum(day.count(name) for day in week)) for name in names}
    shares = _shares(hours, names) or {name: round(1 / len(names), 4) for name in names}
    return {"shares": shares, "kwh": {}, "source": "schedule"}


def _band_shift(names: Sequence[str], telemetry: Telemetry) -> dict[str, str] | None:
    """Return the dearest and the cheapest band: use can move from one to the other."""
    if len(names) < 2:
        return None
    prices = telemetry.band_contract_prices
    if any(name not in prices for name in names):
        prices = telemetry.band_market_prices
    if any(name not in prices for name in names):
        return {"from": names[0], "to": names[-1]}
    dear, cheap = max(names, key=prices.__getitem__), min(names, key=prices.__getitem__)
    return None if dear == cheap else {"from": dear, "to": cheap}


# --- Seasons --------------------------------------------------------------


def _baseline(supply: Sequence[Bill], service: str, start: date, end: date) -> tuple[float, str]:
    """Return the usual quantity of a season for one meter, and how much of it is known."""
    quantity, printed = (
        ("kwh", "monthly_kwh") if service == "electricity" else ("quantity", "monthly_quantity")
    )
    months: dict[date, list[float]] = {}  # quantity and covered days
    for bill in supply:
        record = bill[service]
        for month, covered, weight in _month_weights(bill, record[printed]):
            row = months.setdefault(month, [0.0, 0])
            row[0] += record[quantity] * weight
            row[1] += 0 if bill.get("is_difference") else covered
    months = {month: row for month, row in months.items() if row[1]}
    if not months:
        return 0.0, "average"
    daily = sum(row[0] for row in months.values()) / sum(row[1] for row in months.values())
    usual = {
        month.month: row[0] / row[1] * _days_in(month)
        for month, row in sorted(months.items())
        if row[1] >= _days_in(month) / 2
    }
    total, found = 0.0, 0
    wanted = _months_in(start, end)
    for month, days in wanted:
        if month.month in usual:
            total += usual[month.month] * days / _days_in(month)
            found += 1
        else:
            total += daily * days
    basis = "same_months" if found == len(wanted) else "partly_average" if found else "average"
    return total, basis


def _years_before(start: str, end: str, later_start: date, later_end: date) -> int | None:
    """Return how many years separate two periods of the same season, or None."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    years = round((later_start - first).days / 365.25)
    if years < 1:
        return None
    shift = 12 * years
    close = max(
        abs((add_months(first, shift) - later_start).days),
        abs((add_months(last, shift) - later_end).days),
    )
    return years if close <= SAME_SEASON_DAYS else None


def _season_shares(
    bills: Sequence[Bill], start: date, end: date, names: Sequence[str], usual: dict[str, float]
) -> dict[str, float]:
    """Return the shares of the bands in the latest year with bills of the same season."""
    seasons: dict[int, dict[str, float]] = {}
    for bill in bills:
        years = _years_before(bill["period_start"], bill["period_end"], start, end)
        if years is None:
            continue
        found = seasons.setdefault(years, dict.fromkeys(names, 0.0))
        for name in names:
            found[name] += bill["electricity"]["bands"].get(name, 0.0)
    for years in sorted(seasons):
        if sum(seasons[years].values()) > 50:
            return _shares(seasons[years], names) or usual
    return usual


def _year_over_year(history: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Pair every period of the latest year with the same period of the closest year before."""

    def services(row: Mapping[str, Any]) -> tuple[bool, bool]:
        return bool(row["electricity"] or row["kwh"]), bool(row["gas"] or row["gas_quantity"])

    fields = ("period_start", "period_end", "total", "kwh", "gas_quantity")
    found: dict[tuple[int, int], dict[str, Any]] = {}
    for index in range(len(history) - 1, -1, -1):
        now = history[index]
        start, end = date.fromisoformat(now["period_start"]), date.fromisoformat(now["period_end"])
        season = start.month, end.month
        if season in found:
            continue
        before = next(
            (
                row
                for row in reversed(history[:index])
                if services(row) == services(now)
                and _years_before(row["period_start"], row["period_end"], start, end)
            ),
            None,
        )
        if before is None:
            continue
        delta = round(now["total"] - before["total"], 2)
        found[season] = {
            "previous": {name: before[name] for name in fields},
            "current": {name: now[name] for name in fields},
            "delta": delta,
            "delta_percent": _percent(delta, before["total"]),
        }
    return [found[season] for season in sorted(found)]


def _history(bills: Sequence[Bill]) -> list[dict[str, Any]]:
    """Return one row per period: separate electricity and gas bills of it are added up."""

    def period(bill: Bill) -> tuple[str, str]:
        return bill["period_start"], bill["period_end"]

    out = []
    for (start, end), group in groupby(sorted(bills, key=period), key=period):
        rows = list(group)
        bands: dict[str, float] = {}
        for bill in rows:
            for name, kwh in bill["electricity"]["bands"].items():
                bands[name] = round(bands.get(name, 0.0) + kwh, 3)
        electricity = round(sum(b["electricity"]["total"] for b in rows), 2)
        gas = round(sum(b["gas"]["total"] for b in rows), 2)
        kwh = round(sum(b["electricity"]["kwh"] for b in rows), 2)
        quantity = round(sum(b["gas"]["quantity"] for b in rows), 2)
        out.append(
            {
                "id": rows[0]["id"],
                "period_start": start,
                "period_end": end,
                "electricity": electricity,
                "gas": gas,
                "fees": round(sum(b["fees_total"] for b in rows), 2),
                "other": round(sum(b["other_charges"] for b in rows), 2),
                "total": round(sum(b["energy_total"] for b in rows), 2),
                "kwh": kwh,
                "bands": bands,
                "gas_quantity": quantity,
                "electricity_price": _ratio(electricity, kwh, 6),
                "gas_price": _ratio(gas, quantity, 6),
            }
        )
    return out


# --- All together ---------------------------------------------------------


def _solar(telemetry: Telemetry, price: float | None) -> dict[str, Any]:
    produced, exported = telemetry.solar_kwh, telemetry.exported_kwh
    imported = telemetry.imported_kwh
    used = used_percent = house = sufficiency = savings = None
    if produced:
        used = round(max(0.0, produced - (exported or 0.0)), 1)
        used_percent = _percent(used, produced)
        savings = round(used * price, 2) if price else None
        if imported is not None:
            house = round(used + imported, 1)
            sufficiency = _percent(used, house)
    return {
        "produced_kwh": produced,
        "exported_kwh": exported,
        "imported_kwh": imported,
        "house_kwh": house,
        "self_consumed_kwh": used,
        "self_consumption_percent": used_percent,
        "self_sufficiency_percent": sufficiency,
        "savings": savings,
        "months_covered": telemetry.months_covered,
    }


def _profile(telemetry: Telemetry, band_shares: dict[str, Any]) -> dict[str, Any]:
    charged, discharged = telemetry.battery_charged_kwh, telemetry.battery_discharged_kwh
    return {
        "bands": band_shares,
        "hourly": list(telemetry.hourly),
        "devices": list(telemetry.devices),
        "heating": dict(telemetry.heating),
        "battery": {
            "charged_kwh": charged,
            "discharged_kwh": discharged,
            "roundtrip_percent": min(100.0, _percent(discharged, charged))
            if charged and discharged
            else None,
        },
    }


def _market(telemetry: Telemetry, shares: Mapping[str, float]) -> dict[str, Any]:
    prices = dict(telemetry.band_market_prices)
    weighted = None
    if shares and all(name in prices for name in shares):
        weighted = round(sum(share * prices[name] for name, share in shares.items()), 5)
    return {
        "price": telemetry.market_price if telemetry.market_price is not None else weighted,
        "price_now": telemetry.market_price_now,
        "is_average": telemetry.market_price_is_average,
        "bands": prices,
        "gas_price": telemetry.gas_market_price,
        "gas_is_average": telemetry.gas_market_price_is_average,
        "current_band": telemetry.current_band,
        "unreadable": list(telemetry.unreadable_prices),
    }


def _contract(bills: Sequence[Bill], today: date) -> dict[str, Any]:
    """Return the first expiry among the conditions printed on the latest bills."""
    found = []
    for service, quantity in (("electricity", "kwh"), ("gas", "quantity")):
        latest = next((b[service] for b in reversed(bills) if b[service][quantity] > 0), None)
        if latest and latest["offer_expiry"]:
            found.append((latest["offer_expiry"], service, latest["offer_name"]))
    if not found:
        return {
            "expired": False,
            "expiring_soon": False,
            "expiry_date": None,
            "service": None,
            "offer_name": "",
        }
    expiry, service, offer = min(found)
    days = (date.fromisoformat(expiry) - today).days
    return {
        "expired": days < 0,
        "expiring_soon": 0 <= days <= EXPIRING_SOON_DAYS,
        "expiry_date": expiry,
        "service": service,
        "offer_name": offer,
    }


def _last_12_months(
    bills: Sequence[Bill], amounts: Callable[[Bill], Mapping[str, float]]
) -> tuple[dict[str, float], set[date]]:
    """Add up what falls in the 12 months before the end of the latest bill."""
    totals: dict[str, float] = {}
    covered: set[date] = set()
    if not bills:
        return totals, covered
    last = max(_end(b) for b in bills)
    first = add_months(last + timedelta(days=1), -12)
    for bill in bills:
        start, end = _start(bill), _end(bill)
        days = [date.fromordinal(d) for d in range(start.toordinal(), end.toordinal() + 1)]
        inside = [d for d in days if d >= first]
        covered.update(inside)
        for name, value in amounts(bill).items():
            totals[name] = totals.get(name, 0.0) + value * len(inside) / len(days)
    return totals, covered


def _energy_amounts(bill: Bill) -> dict[str, float]:
    return {
        "total": bill["energy_total"],
        "electricity": bill["electricity"]["total"],
        "gas": bill["gas"]["total"],
        "fees": bill["fees_total"],
        "other": bill["other_charges"],
        "kwh": bill["electricity"]["kwh"],
        "gas_quantity": bill["gas"]["quantity"],
    }


def _rolling_year(bills: Sequence[Bill]) -> dict[str, Any]:
    """Return what the last 12 months of bills cost."""
    energy, covered = _last_12_months([b for b in bills if has_energy(b)], _energy_amounts)
    services, _ = _last_12_months(
        [b for b in bills if b["other_services"]],
        lambda bill: {"other_services": bill["other_services_total"]},
    )
    _, gas_days = _last_12_months([b for b in bills if b["gas"]["quantity"] > 0], _energy_amounts)
    names = ("total", "electricity", "gas", "fees", "other", "kwh", "gas_quantity")
    totals = dict.fromkeys((*names, "other_services"), 0.0) | energy | services
    months = min(12, max(1, round(len(covered) / 30.4))) if covered else 0
    return {
        **{k: round(v, 1 if k in ("kwh", "gas_quantity") else 2) for k, v in totals.items()},
        "electricity_price": _ratio(totals["electricity"], totals["kwh"]),
        "gas_price": _ratio(totals["gas"], totals["gas_quantity"]),
        "monthly_average": round(totals["total"] / months, 2) if months else 0.0,
        "months_covered": months,
        "gas_months_covered": round(len(gas_days) / 30.4),
        "period_start": min(covered).isoformat() if covered else None,
        "period_end": max(covered).isoformat() if covered else None,
    }


def _base_gas(supplies: Sequence[Sequence[Bill]], per_m3: float) -> float:
    """Return the gas of a month without heating: that of the month with the least use."""
    months: dict[date, list[float]] = {}
    for supply in supplies:
        for bill in supply:
            for month, covered, weight in _month_weights(bill, bill["gas"]["monthly_quantity"]):
                row = months.setdefault(month, [0.0, 0])
                row[0] += bill["gas"]["quantity"] * weight
                row[1] = min(_days_in(month), row[1] + covered)
    whole = {month: row[0] for month, row in months.items() if row[1] >= 0.9 * _days_in(month)}
    if len({month.month for month in whole}) >= 9:
        return min(whole.values())
    return DEFAULT_BASE_GAS_M3 * per_m3


def _in_cycle(
    monthly: Mapping[int, float], whole_year: float | None, start: date, end: date
) -> float:
    """Return the part of a yearly quantity that falls in a cycle."""
    shares = _month_shares(start, end)
    if monthly:
        return round(sum(monthly.get(month, 0.0) * share for month, share in shares), 1)
    return round((whole_year or 0.0) * sum(share for _, share in shares) / 12, 1)


def _blend(metered: float | None, usual: float, elapsed: int, days: int) -> float:
    """Complete the cycle in progress: the meter counts more as the days go by."""
    if not metered or elapsed < 2:
        return usual
    weight = min(0.85, elapsed / days)
    daily = weight * metered / elapsed + (1 - weight) * usual / days
    return metered + (days - elapsed) * daily


def compute_analytics(
    bills: Sequence[Bill],
    telemetry: Telemetry | None = None,
    config: Mapping[str, Any] | None = None,
    today: date | None = None,
    *,
    bands: Sequence[str] = (),
    week: WeekGrid | None = None,
    fees: Sequence[Mapping[str, Any]] = (),
    kwh_per_m3: float = DEFAULT_KWH_PER_M3,
) -> dict[str, Any]:
    """Compute everything the sensors, the card and the assistant show."""
    telemetry, config, week = telemetry or Telemetry(), config or {}, week or []
    today = today or date.today()
    gas_unit = config.get("gas_unit") or CUBIC_METERS
    saved = sorted(bills, key=bill_sort_key)
    issued = [b for b in saved if has_energy(b)]  # they give cycle and conditions
    ordered, replaced = bills_that_count(saved)
    energy = [b for b in ordered if has_energy(b)]
    names = band_names(energy, bands)
    band_shares = _band_shares(energy, names, week, telemetry) if names else {"shares": {}}
    shares = band_shares["shares"]
    year = _rolling_year(ordered)
    market = _market(telemetry, shares)
    length = cycle_months(issued, config)
    start, end, elapsed = next_cycle(issued, config, today)
    cycles = [(start, end)] if energy else []
    while cycles and len(cycles) < round(12 / length):
        following = cycles[-1][1] + timedelta(days=1)
        cycles.append((following, add_months(following, length) - timedelta(days=1)))

    supplies = {service: _supplies(energy, service) for service in ("electricity", "gas")}
    usual = {
        service: [[_baseline(supply, service, *cycle) for cycle in cycles] for supply in groups]
        for service, groups in supplies.items()
    }
    electricity = _combine(
        [
            _electricity_tariff(supply[-1], market["price"], config)
            for supply in supplies["electricity"]
        ]
    )
    gas = _combine([_gas_tariff(supply, market["gas_price"], config) for supply in supplies["gas"]])
    base_gas = _base_gas(supplies["gas"], kwh_per_m3 if gas_unit == KWH else 1.0)

    forecast = []
    for index, (start, end) in enumerate(cycles):
        days = (end - start).days + 1
        kwh = sum(rows[index][0] for rows in usual["electricity"])
        quantity = sum(rows[index][0] for rows in usual["gas"])
        known = [rows[index][1] for rows in (*usual["electricity"], *usual["gas"])]
        if index == 0:
            kwh = _blend(telemetry.meter_kwh, kwh, elapsed, days) if electricity else 0.0
            quantity = _blend(telemetry.meter_gas, quantity, elapsed, days) if gas else 0.0
        season = _season_shares(energy, start, end, names, shares)
        cost = (
            round(kwh * electricity["variable"] + electricity["fixed_monthly"] * length, 2)
            if electricity
            else 0.0
        )
        gas_cost = (
            round(quantity * gas["variable"] + gas["fixed_monthly"] * length, 2) if gas else 0.0
        )
        due = expected_fees(start, end, fees)

        forecast.append(
            {
                "id": f"forecast_{index + 1}",
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "months": length,
                "electricity": cost,
                "gas": gas_cost,
                "fees": due,
                "other": 0.0,
                "total": round(cost + gas_cost + due, 2),
                "kwh": round(kwh, 1),
                "band_shares": season,
                "bands": {name: round(kwh * share, 1) for name, share in season.items()},
                "gas_quantity": round(quantity, 1),
                "base_gas": round(min(quantity, base_gas * length), 1),
                "solar_kwh": _in_cycle(telemetry.monthly_solar, telemetry.solar_kwh, start, end),
                "exported_kwh": _in_cycle(
                    telemetry.monthly_export, telemetry.exported_kwh, start, end
                ),
                "method": known[0] if known else "average",
            }
        )

    summed = {
        name: round(sum(row[name] for row in forecast), 2)
        for name in ("total", "electricity", "gas", "fees", "kwh", "gas_quantity")
    }
    # Less than a year of bills cannot be compared with a year of forecast.
    whole_year = year["months_covered"] >= 11 and year["total"] > 0
    delta = round(summed["total"] - year["total"], 2) if whole_year else None
    upcoming = forecast[0] if forecast else {}
    history = _history(energy)
    return {
        "bills_count": len(ordered),
        "latest_bill": issued[-1] if issued else saved[-1] if saved else None,
        "replaced_bills": replaced,
        "gas_unit": gas_unit,
        "kwh_per_m3": kwh_per_m3,
        "bands": names,
        "rolling_12m": year,
        "next_bill": {
            "period_start": upcoming.get("period_start"),
            "period_end": upcoming.get("period_end"),
            **{name: upcoming.get(name) for name in summed},
            "meter_kwh": telemetry.meter_kwh,
            "meter_gas": telemetry.meter_gas,
            "days_elapsed": elapsed if forecast else 0,
            "total_days": (
                date.fromisoformat(upcoming["period_end"])
                - date.fromisoformat(upcoming["period_start"])
            ).days
            + 1
            if forecast
            else 0,
            "method": upcoming.get("method", "waiting_for_bills"),
            "uses_meters": bool(
                forecast and elapsed >= 2 and (telemetry.meter_kwh or telemetry.meter_gas)
            ),
        },
        "annual_forecast": {
            **(summed if forecast else dict.fromkeys(summed)),
            "delta": delta,
            "delta_percent": _percent(delta, year["total"]) if whole_year else None,
        },
        # What the sun saves is energy: the fixed costs stay.
        "solar_12m": _solar(
            telemetry, electricity["variable"] if electricity else year["electricity_price"]
        ),
        "contract": _contract(issued, today),
        "tariff": {
            "electricity": electricity,
            "gas": gas,
            "market": market,
            "band_contract_prices": dict(telemetry.band_contract_prices),
            "band_shift": _band_shift(names, telemetry),
        },
        "profile": _profile(telemetry, band_shares),
        "history": history,
        "forecast": forecast,
        "monthly": _by_month(energy),
        "year_over_year": _year_over_year(history),
    }
