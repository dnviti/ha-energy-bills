"""Offers of other suppliers, and what a year would cost with them or with other habits."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Final

from .bands import minutes
from .errors import BillsError
from .models import document_id, parse_float, parse_optional_float, slugify_id
from .units import DEFAULT_KWH_PER_M3, KWH, gas_factor

BATTERY_ROUNDTRIP: Final = 0.85
# Share of extra solar production that the home uses at once, without storing it.
DIRECT_USE_OF_MORE_SUN: Final = 0.45
DIRECT_USE_OF_LESS_SUN: Final = 0.55
HEATING_CHANGE_PER_DEGREE: Final = 0.07
MIN_TEMPERATURE_C, MAX_TEMPERATURE_C = 10.0, 28.0

# Limits of each change, as accepted from the simulator.
CHANGE_LIMITS: Final[Mapping[str, tuple[float, float]]] = {
    "band_shift_percent": (0, 80),
    "shift_to_solar_kwh_year": (0, 100_000),
    "solar_production_percent": (-50, 100),
    "battery_capture_percent": (0, 90),
    "extra_kwh_month": (-10_000, 10_000),
    "gas_saving_percent": (-60, 50),
    "market_price_percent": (-60, 100),
    "gas_market_price_percent": (-60, 100),
    "temperature_delta_c": (-10, 10),
}


def schedule_metrics(slots: Sequence[Any]) -> dict[str, Any]:
    """Return the valid slots of a day in order, and their average temperature in °C."""
    by_minute: dict[int, dict[str, Any]] = {}
    for slot in slots:
        if not isinstance(slot, Mapping):
            continue
        temperature = parse_optional_float(slot.get("temperature"))
        try:
            start = minutes(str(slot.get("time") or "")) % 1440
        except ValueError:
            continue
        if temperature is None:
            continue
        by_minute[start] = {
            "time": f"{start // 60:02d}:{start % 60:02d}",
            "temperature": round(min(max(temperature, MIN_TEMPERATURE_C), MAX_TEMPERATURE_C), 2),
        }
    starts = sorted(by_minute)
    weighted = 0.0
    for index, start in enumerate(starts):
        following = starts[(index + 1) % len(starts)]
        weighted += ((following - start) % 1440 or 1440) * by_minute[start]["temperature"]
    return {
        "slots": [by_minute[start] for start in starts],
        "average_c": round(weighted / 1440, 2) if starts else None,
    }


# --- Offers ---------------------------------------------------------------


def _normalize_service(raw: Any, prefix: str) -> dict[str, Any] | None:
    """Return the terms of one service. Prices are per kWh, or per unit of gas."""
    if not isinstance(raw, Mapping) or not raw:
        return None
    price, spread = parse_optional_float(raw.get("price")), parse_optional_float(raw.get("spread"))
    band_prices = {
        str(name).strip(): round(value, 6)
        for name, item in (
            raw["band_prices"] if isinstance(raw.get("band_prices"), Mapping) else {}
        ).items()
        if (value := parse_optional_float(item)) is not None
    }
    kind = str(raw.get("pricing_type") or "").strip().lower()
    if kind not in ("fixed", "indexed"):
        kind = "indexed" if spread is not None and price is None and not band_prices else "fixed"
    if kind == "fixed" and price is None and not band_prices:
        raise BillsError(f"offer_without_{prefix}_price")
    losses = parse_optional_float(raw.get("loss_percent"))
    monthly = parse_optional_float(raw.get("monthly_fee"))
    if monthly is None:
        monthly = parse_float(raw.get("yearly_fee")) / 12
    return {
        "pricing_type": kind,
        "price": round(price, 6) if kind == "fixed" and price is not None else None,
        "band_prices": band_prices if kind == "fixed" else {},
        "spread": round(spread or 0.0, 6) if kind == "indexed" else None,
        "all_in": raw.get("all_in") is True,
        "tax_included": raw.get("tax_included") is True,
        "loss_percent": None if losses is None else round(max(0.0, losses), 2),
        "monthly_fee": round(max(0.0, monthly), 2),
        "yearly_discount": round(max(0.0, parse_float(raw.get("yearly_discount"))), 2),
    }


def normalize_offer(raw: Mapping[str, Any], *, default_source: str = "manual") -> dict[str, Any]:
    """Check an offer typed by hand or read by a model, and return its normal form."""
    if not isinstance(raw, Mapping):
        raise BillsError("offer_not_an_object")
    electricity = _normalize_service(raw.get("electricity"), "electricity")
    gas = _normalize_service(raw.get("gas"), "gas")
    if electricity is None and gas is None:
        raise BillsError("offer_without_prices")
    if gas:
        gas = {k: v for k, v in gas.items() if k not in ("band_prices", "loss_percent")}
        gas["unit"] = str(raw["gas"].get("unit") or "").strip() or None
        if gas["unit"]:
            gas_factor(gas["unit"], KWH, DEFAULT_KWH_PER_M3)  # refuses an unknown unit
    supplier = str(raw.get("supplier") or "").strip()
    name = str(raw.get("name") or "").strip() or supplier or "Offer"
    return {
        "id": slugify_id(str(raw["id"])) if raw.get("id") else document_id(name, supplier, name),
        "name": name,
        "supplier": supplier,
        "duration_months": max(0, int(parse_float(raw.get("duration_months")))) or 12,
        "electricity": electricity,
        "gas": gas,
        "source": str(raw.get("source") or default_source).strip(),
        "created_at": str(raw.get("created_at") or datetime.now(UTC).isoformat(timespec="seconds")),
        "notes": str(raw.get("notes") or "").strip(),
    }


def _final_costs(
    terms: Mapping[str, Any], tariff: Mapping[str, Any], prices: Mapping[str, float]
) -> tuple[dict[str, float], float]:
    """Turn supplier prices into final ones: VAT, losses, network and levies added if missing."""
    tax = 1.0 if terms["tax_included"] else 1 + tariff["vat"]
    percent = terms.get("loss_percent")
    if percent is not None:
        losses = 1 + percent / 100
    else:  # not mentioned: those of the present tariff, unless the price has everything
        losses = 1.0 if terms["all_in"] else 1 + tariff.get("losses", 0.0)
    network = 0.0 if terms["all_in"] else tariff["network_variable"]
    network_fixed = 0.0 if terms["all_in"] else tariff["network_fixed_monthly"]
    variable = {name: price * losses * tax + network for name, price in prices.items()}
    fixed = network_fixed + terms["monthly_fee"] * tax - terms["yearly_discount"] / 12
    return variable, max(0.0, fixed)


# --- Simulation -----------------------------------------------------------

type Rates = tuple[dict[str, float], float]  # price of each band, fixed cost of a month


def _current_electricity(
    analytics: Mapping[str, Any], names: Sequence[str], market: float
) -> Rates:
    """Return the present price of each band; `market` multiplies the wholesale price."""
    tariffs, shares = analytics["tariff"], analytics["profile"]["bands"]["shares"]
    tariff = tariffs["electricity"]
    contract, wholesale = tariffs["band_contract_prices"], tariffs["market"]["bands"]
    gross = (1 + tariff["vat"]) * (1 + tariff["losses"])
    follows_market = bool(tariff["market_price_on_bill"])
    price = tariff["variable"]
    if follows_market:
        price += tariff["reference_market_price"] * (market - 1) * gross
    if all(name in contract for name in names):
        source, factor = contract, 1.0
    elif follows_market and all(name in wholesale for name in names):
        source, factor = wholesale, market * gross
    else:
        source, factor = dict.fromkeys(names, 0.0), 0.0
    average = sum(shares.get(name, 1.0) * source[name] for name in names)
    return (
        {name: max(0.0, price + (source[name] - average) * factor) for name in names},
        tariff["fixed_monthly"],
    )


def _offer_electricity(
    analytics: Mapping[str, Any], names: Sequence[str], market: float, terms: Mapping[str, Any]
) -> Rates:
    tariff, wholesale = analytics["tariff"]["electricity"], analytics["tariff"]["market"]
    if terms["pricing_type"] == "fixed":
        known, usual = terms["band_prices"], terms["price"]
        if usual is None:
            usual = sum(known.values()) / len(known)
        prices = {name: known.get(name, usual) for name in names}
    else:
        reference = wholesale["price"]
        if reference is None:
            reference = tariff["reference_market_price"]
        if reference is None:
            raise BillsError("market_price_missing")
        prices = {
            name: wholesale["bands"].get(name, reference) * market + terms["spread"]
            for name in names
        }
    return _final_costs(terms, tariff, prices)


def _is_estimated(terms: Mapping[str, Any] | None, tariff: Mapping[str, Any] | None) -> bool:
    """Return True if the cost of an offer needs something that nobody gave."""
    if not terms or not tariff or terms["all_in"]:
        return False
    losses_guessed = bool(tariff.get("losses")) and terms.get("loss_percent") is None
    return tariff["network_estimated"] or losses_guessed


def _current_gas(analytics: Mapping[str, Any], market: float) -> Rates:
    tariff = analytics["tariff"]["gas"]
    price = tariff["variable"]
    if tariff["market_price_on_bill"]:
        price += tariff["reference_market_price"] * (market - 1) * (1 + tariff["vat"])
    return {"": max(0.0, price)}, tariff["fixed_monthly"]


def _offer_gas(analytics: Mapping[str, Any], market: float, terms: Mapping[str, Any]) -> Rates:
    tariff = analytics["tariff"]["gas"]
    unit = analytics["gas_unit"]
    factor = gas_factor(terms["unit"] or unit, unit, analytics["kwh_per_m3"])
    if terms["pricing_type"] == "fixed":
        price = terms["price"] / factor
    else:
        reference = analytics["tariff"]["market"]["gas_price"]
        if reference is None:
            reference = tariff["reference_market_price"]
        if reference is None:
            raise BillsError("gas_market_price_missing")
        price = reference * market + terms["spread"] / factor
    return _final_costs(terms, tariff, {"": price})


def _clean_changes(raw: Mapping[str, Any] | None) -> dict[str, float]:
    return {
        name: min(max(parse_float((raw or {}).get(name)), low), high)
        for name, (low, high) in CHANGE_LIMITS.items()
    }


def _temperatures(
    heating: Mapping[str, Any], raw: Mapping[str, Any] | None, delta: float
) -> tuple[float | None, float]:
    """Return the simulated average temperature, if known, and the change from today's."""
    usual = parse_optional_float(heating.get("average_c"))
    slots = (raw or {}).get("heating_slots")
    if isinstance(slots, list) and usual is not None:
        planned = schedule_metrics(slots)["average_c"]
        if planned is not None:
            delta += planned - usual
    return (None if usual is None else round(usual + delta, 2)), round(delta, 2)


def _usage(
    analytics: Mapping[str, Any],
    changes: Mapping[str, float],
    temperature_delta: float,
    names: Sequence[str],
) -> list[dict[str, Any]]:
    """Return what every forecast period uses once the habits have changed."""
    forecast = analytics["forecast"]
    shift = analytics["tariff"]["band_shift"]
    exported_year = sum(row["exported_kwh"] for row in forecast)
    heating = max(0.45, 1 + HEATING_CHANGE_PER_DEGREE * temperature_delta)
    gas_factor = max(0.35, (1 - changes["gas_saving_percent"] / 100) * heating)
    out = []
    for row in forecast:
        more_sun = row["solar_kwh"] * changes["solar_production_percent"] / 100
        direct = more_sun * (DIRECT_USE_OF_MORE_SUN if more_sun >= 0 else DIRECT_USE_OF_LESS_SUN)
        surplus = max(0.0, row["exported_kwh"] + more_sun - direct)
        weight = row["exported_kwh"] / exported_year if exported_year > 0 else 1 / len(forecast)
        moved = min(surplus, changes["shift_to_solar_kwh_year"] * weight, row["kwh"])
        surplus -= moved
        stored = min(
            surplus * changes["battery_capture_percent"] / 100 * BATTERY_ROUNDTRIP,
            row["kwh"] - moved,
        )
        saved = direct + moved + stored
        kwh = max(0.0, row["kwh"] + changes["extra_kwh_month"] * row["months"] - saved)

        shares = dict(row["band_shares"]) or dict.fromkeys(names, 1.0)
        if shift:
            part = shares[shift["from"]] * changes["band_shift_percent"] / 100
            shares[shift["from"]] -= part
            shares[shift["to"]] += part

        space_heating = row["gas_quantity"] - row["base_gas"]
        out.append(
            {
                "kwh": kwh,
                "bands": {name: kwh * share for name, share in shares.items()},
                "gas_quantity": row["base_gas"] + space_heating * gas_factor,
                "solar_kwh": max(0.0, row["solar_kwh"] + more_sun),
                "exported_kwh": max(0.0, surplus - stored / BATTERY_ROUNDTRIP),
                "saved_by_sun": min(row["kwh"], max(0.0, saved)),
            }
        )
    return out


def _cost(rates: Rates | None, quantities: Mapping[str, float], months: int) -> float:
    if rates is None:
        return 0.0
    prices, fixed = rates
    return sum(kwh * prices[name] for name, kwh in quantities.items()) + fixed * months


def simulate(
    analytics: Mapping[str, Any],
    raw_changes: Mapping[str, Any] | None = None,
    *,
    offer: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Return the next 12 months with other habits and, if given, with an offer.

    Without changes and without an offer the result is exactly the forecast.
    """
    forecast = analytics["forecast"]
    if not forecast:
        return None
    names = analytics["bands"] or [""]
    changes = _clean_changes(raw_changes)
    average, delta_c = _temperatures(
        analytics["profile"]["heating"], raw_changes, changes["temperature_delta_c"]
    )
    usage = _usage(analytics, changes, delta_c, names)
    unchanged = _usage(analytics, dict.fromkeys(CHANGE_LIMITS, 0.0), 0.0, names)
    tariffs = analytics["tariff"]
    market = 1 + changes["market_price_percent"] / 100
    gas_market = 1 + changes["gas_market_price_percent"] / 100

    electricity_offer = (offer or {}).get("electricity") if tariffs["electricity"] else None
    gas_offer = (offer or {}).get("gas") if tariffs["gas"] else None
    if offer and not electricity_offer and not gas_offer:
        raise BillsError("offer_for_a_service_not_used")
    now = _current_electricity(analytics, names, 1.0) if tariffs["electricity"] else None
    gas_now = _current_gas(analytics, 1.0) if tariffs["gas"] else None
    then, gas_then = now, gas_now
    if electricity_offer:
        then = _offer_electricity(analytics, names, market, electricity_offer)
    elif now:
        then = _current_electricity(analytics, names, market)
    if gas_offer:
        gas_then = _offer_gas(analytics, gas_market, gas_offer)
    elif gas_now:
        gas_then = _current_gas(analytics, gas_market)

    rows = []
    for row, used, usual in zip(forecast, usage, unchanged, strict=True):
        months = row["months"]
        electricity = _cost(then, used["bands"], months)
        gas = _cost(gas_then, {"": used["gas_quantity"]}, months)
        if not electricity_offer:
            # The band prices reproduce the forecast with a small error: take it away.
            electricity += row["electricity"] - _cost(now, usual["bands"], months)
        if not gas_offer:
            gas += row["gas"] - _cost(gas_now, {"": usual["gas_quantity"]}, months)
        electricity, gas = round(electricity, 2), round(gas, 2)
        total = round(electricity + gas + row["fees"], 2)
        rows.append(
            {
                "id": row["id"],
                "period_start": row["period_start"],
                "period_end": row["period_end"],
                "electricity": electricity,
                "gas": gas,
                "fees": row["fees"],
                "other": 0.0,
                "total": total,
                "forecast_total": row["total"],
                "delta": round(total - row["total"], 2),
                "kwh": round(used["kwh"], 1),
                "bands": {name: round(kwh, 1) for name, kwh in used["bands"].items() if name},
                "gas_quantity": round(used["gas_quantity"], 1),
                "solar_kwh": round(used["solar_kwh"], 1),
                "exported_kwh": round(used["exported_kwh"], 1),
            }
        )

    summed = {
        name: round(sum(row[name] for row in rows), 2)
        for name in ("total", "electricity", "gas", "fees", "delta", "kwh", "gas_quantity")
    }
    usual_total = summed["total"] - summed["delta"]
    kwh = sum(used["kwh"] for used in usage)
    return {
        "offer_id": offer["id"] if offer else None,
        # The network charges of this home were guessed, and with them the cost of the offer.
        "estimated": _is_estimated(electricity_offer, tariffs["electricity"])
        or _is_estimated(gas_offer, tariffs["gas"]),
        "annual": {
            **summed,
            "delta_percent": round(summed["delta"] / usual_total * 100, 1)
            if usual_total > 0
            else 0.0,
        },
        "electricity_price": round(summed["electricity"] / summed["kwh"], 4)
        if summed["kwh"] > 0 and tariffs["electricity"]
        else None,
        "gas_price": round(summed["gas"] / summed["gas_quantity"], 4)
        if summed["gas_quantity"] > 0
        else None,
        "band_shares": {
            name: round(sum(used["bands"][name] for used in usage) / kwh, 4) if kwh > 0 else 0.0
            for name in analytics["bands"]
        },
        "average_temperature_c": average,
        "temperature_delta_c": delta_c,
        "more_solar_used_kwh": round(sum(used["saved_by_sun"] for used in usage), 1),
        "gas_saved": round(
            sum(
                u["gas_quantity"] - n["gas_quantity"] for u, n in zip(unchanged, usage, strict=True)
            ),
            1,
        ),
        "forecast": rows,
    }


def evaluate_offers(
    offers: Sequence[Mapping[str, Any]],
    analytics: Mapping[str, Any],
    changes: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return every offer with its yearly cost, the cheapest first.

    An offer that cannot be compared keeps its place at the end, with the reason.
    """
    results = []
    for offer in offers:
        entry: dict[str, Any] = {"offer_id": offer["id"], "result": None, "problem": None}
        try:
            entry["result"] = simulate(analytics, changes, offer=offer)
        except BillsError as err:
            entry["problem"] = err.key
        results.append(entry)
    results.sort(key=lambda e: e["result"]["annual"]["total"] if e["result"] else float("inf"))
    return results
