"""Averages, forecasts, offers and changes of habits."""

from datetime import date, timedelta
from random import Random

import pytest
from samples import BANDS, FEE, FIXED_OFFER, GAS_ONLY_KWH, WATER, raw_bills

from custom_components.energy_bills.bands import build_week
from custom_components.energy_bills.errors import BillsError
from custom_components.energy_bills.forecast import (
    Telemetry,
    add_months,
    compute_analytics,
    cycle_months,
    expected_fees,
    next_cycle,
)
from custom_components.energy_bills.models import normalize_bill
from custom_components.energy_bills.offers import (
    evaluate_offers,
    normalize_offer,
    schedule_metrics,
    simulate,
)

TODAY = date(2026, 12, 16)
HEATING = schedule_metrics(
    [
        {"time": "06:30", "temperature": 18},
        {"time": "09:00", "temperature": 20},
        {"time": "17:30", "temperature": 18},
    ]
)
TELEMETRY = {
    "meter_kwh": 320.0,
    "market_price": 0.25,
    "band_market_prices": {"Peak": 0.27, "Shoulder": 0.26, "Night": 0.22},
    "solar_kwh": 8000.0,
    "exported_kwh": 3000.0,
    "imported_kwh": 9000.0,
    "months_covered": 12,
    "band_kwh": {"Peak": 2500.0, "Shoulder": 2500.0, "Night": 5000.0},
    "heating": HEATING,
}


def analyse(bills=None, config=None, bands=BANDS, fees=(FEE,), **telemetry):
    bills = [normalize_bill(raw) for raw in (raw_bills() if bills is None else bills)]
    return compute_analytics(
        bills,
        Telemetry(**telemetry),
        config,
        TODAY,
        bands=[band["name"] for band in bands],
        week=build_week(bands),
        fees=fees,
    )


def test_last_12_months_leave_out_the_year_before():
    year = analyse()["rolling_12m"]
    assert (year["total"], year["kwh"], year["gas_quantity"]) == (1538, 2500, 520)
    assert (year["period_start"], year["period_end"]) == ("2025-12-01", "2026-11-30")
    assert year["months_covered"] == 4


def test_next_bill_blends_meters_and_history():
    result = analyse(meter_kwh=320.0, market_price=0.22)
    bill = result["next_bill"]
    assert (bill["period_start"], bill["period_end"]) == ("2026-12-01", "2027-01-31")
    assert (bill["days_elapsed"], bill["total_days"]) == (16, 62)
    assert bill["fees"] == 18
    assert (bill["method"], bill["uses_meters"]) == ("same_months", True)
    assert 320 < bill["kwh"] < 1500
    assert bill["gas_quantity"] == 400
    assert bill["total"] == pytest.approx(bill["electricity"] + bill["gas"] + 18)


def test_year_over_year_solar_and_contract():
    result = analyse(**TELEMETRY)
    (pair,) = result["year_over_year"]
    assert (pair["previous"]["total"], pair["current"]["total"], pair["delta"]) == (420, 620, 200)
    solar = result["solar_12m"]
    assert (solar["self_consumed_kwh"], solar["self_consumption_percent"]) == (5000, 62.5)
    assert solar["self_sufficiency_percent"] == 35.7
    assert result["contract"] == {
        "expired": True,
        "expiring_soon": False,
        "expiry_date": "2026-03-16",
        "service": "electricity",
        "offer_name": "Example Flex",
    }


def test_no_bills_and_no_meters():
    result = analyse([], bands=(), fees=())
    assert result["bills_count"] == 0
    assert result["forecast"] == []
    assert result["next_bill"]["total"] is None
    assert result["next_bill"]["method"] == "waiting_for_bills"
    assert simulate(result) is None
    assert evaluate_offers([normalize_offer(FIXED_OFFER)], result)[0]["result"] is None


@pytest.mark.parametrize("cycle", ["1", "2", "3", "4", "6", "12"])
def test_every_billing_cycle_covers_a_year(cycle):
    result = analyse(config={"billing_cycle": cycle})
    rows = result["forecast"]
    assert sum(row["months"] for row in rows) == 12
    assert (rows[0]["period_start"], rows[-1]["period_end"]) == ("2026-12-01", "2027-11-30")
    assert result["annual_forecast"]["fees"] == 90


def test_cycle_follows_the_latest_energy_bill():
    bills = [normalize_bill(raw) for raw in (*raw_bills(), WATER)]
    assert cycle_months(bills, {}) == 2
    assert cycle_months(bills, {"billing_cycle": "auto"}) == 2
    assert cycle_months([], {}) == 1
    # A late bill does not stretch the cycle over the meters of the next one.
    start, end, elapsed = next_cycle(bills, {}, date(2027, 3, 1))
    assert (start, end, elapsed) == (date(2026, 12, 1), date(2027, 1, 31), 62)


def test_fees_follow_their_months():
    assert expected_fees(date(2026, 12, 1), date(2027, 1, 31), [FEE]) == 18
    assert expected_fees(date(2026, 10, 1), date(2026, 11, 30), [FEE]) == 0
    assert expected_fees(date(2026, 1, 1), date(2026, 3, 31), [{"amount": 120}]) == 30


def test_other_bills_stay_out_of_the_energy_totals():
    plain, mixed = analyse(), analyse([*raw_bills(), WATER])
    assert mixed["rolling_12m"]["other_services"] == 96.4
    for name in ("total", "period_end", "months_covered"):
        assert mixed["rolling_12m"][name] == plain["rolling_12m"][name]
    assert mixed["annual_forecast"] == plain["annual_forecast"]
    only_water = analyse([WATER])
    assert only_water["latest_bill"]["supplier"] == "Sample Water"
    assert only_water["forecast"] == []


def test_separate_electricity_and_gas_bills_count_as_one_period():
    together = raw_bills()
    apart = []
    for raw in together:
        shared = {k: raw[k] for k in ("supplier", "period_start", "period_end")}
        fees = sum(fee["amount"] for fee in raw.get("fees", ()))
        electricity, gas = raw["electricity"], raw["gas"]
        apart += [
            {
                **shared,
                "invoice_number": f"E{raw['invoice_number']}",
                "total": electricity["total"] + fees,
                "fees": raw.get("fees"),
                "electricity": electricity,
            },
            {
                **shared,
                "invoice_number": f"G{raw['invoice_number']}",
                "total": gas["total"],
                "gas": gas,
            },
        ]
    one, two = analyse(together), analyse(apart)
    assert two["bills_count"] == 6
    for name in ("rolling_12m", "next_bill", "annual_forecast", "monthly", "tariff"):
        assert two[name] == one[name], name
    assert len(two["history"]) == 3


def test_electricity_only_home():
    result = analyse(
        [{k: v for k, v in raw.items() if k != "gas"} | {"total": 0} for raw in raw_bills()]
    )
    assert result["tariff"]["gas"] is None
    assert result["annual_forecast"]["gas"] == 0
    simulated = simulate(result, {"gas_saving_percent": 50, "temperature_delta_c": -3})
    assert simulated["annual"]["delta"] == 0


def test_bands_from_meters_bills_or_schedule():
    assert analyse(**TELEMETRY)["profile"]["bands"]["source"] == "meters"
    billed = analyse()["profile"]["bands"]
    assert (billed["source"], billed["shares"]["Night"]) == ("bills", 0.5)
    # Without settings the bands printed on the bills are used.
    assert analyse(bands=())["bands"] == ["Peak", "Shoulder", "Night"]
    raw = [{**b, "electricity": {**b["electricity"], "bands": None}} for b in raw_bills()]
    scheduled = analyse(raw)["profile"]["bands"]
    assert scheduled["source"] == "schedule"
    assert scheduled["shares"]["Peak"] == pytest.approx(55 / 168, abs=1e-4)
    assert analyse(raw, bands=())["bands"] == []


def test_one_band_all_day_can_be_simulated():
    raw = [{**b, "electricity": {**b["electricity"], "bands": None}} for b in raw_bills()]
    result = analyse(raw, bands=())
    offer = normalize_offer(FIXED_OFFER)
    simulated = simulate(result, {"band_shift_percent": 50}, offer=offer)
    assert simulated["band_shares"] == {}
    assert simulated["forecast"][0]["bands"] == {}
    assert simulate(result, {"band_shift_percent": 50})["annual"]["delta"] == 0


def test_no_changes_is_exactly_the_forecast():
    result = analyse(**TELEMETRY)
    simulated = simulate(result)
    assert simulated["annual"]["delta"] == 0
    assert [r["total"] for r in simulated["forecast"]] == [r["total"] for r in result["forecast"]]


def test_changes_of_habits():
    result = analyse(**TELEMETRY)
    simulated = simulate(
        result,
        {"band_shift_percent": 40, "shift_to_solar_kwh_year": 1500, "temperature_delta_c": -1.5},
    )
    assert result["tariff"]["band_shift"] == {"from": "Peak", "to": "Night"}
    assert simulated["annual"]["total"] < result["annual_forecast"]["total"]
    assert simulated["more_solar_used_kwh"] > 1000
    assert simulated["gas_saved"] > 20
    assert simulated["band_shares"]["Peak"] < 0.2
    assert simulated["average_temperature_c"] == pytest.approx(HEATING["average_c"] - 1.5)


def test_moving_use_between_bands_with_contract_prices():
    prices = {"Peak": 0.40, "Shoulder": 0.30, "Night": 0.20}
    result = analyse(band_contract_prices=prices)
    simulated = simulate(result, {"band_shift_percent": 50})
    moved = sum(row["kwh"] * row["band_shares"]["Peak"] for row in result["forecast"]) / 2
    assert simulated["annual"]["delta"] == pytest.approx(-moved * 0.20, rel=0.01)


def test_market_change_counts_only_for_tariffs_that_follow_it():
    change = {"market_price_percent": 50}
    assert simulate(analyse(**TELEMETRY), change)["annual"]["delta"] > 0
    raw = [
        {**b, "electricity": {**b["electricity"], "market_price_average": None}}
        for b in raw_bills()
    ]
    assert simulate(analyse(raw, **TELEMETRY), change)["annual"]["delta"] == 0


def test_changes_are_limited():
    result = analyse(**TELEMETRY)
    assert simulate(result, {"gas_saving_percent": 900}) == simulate(
        result, {"gas_saving_percent": 50}
    )
    assert simulate(result, {"extra_kwh_month": "nonsense", "heating_slots": "x"}) == simulate(
        result
    )


def test_fixed_offer_against_a_dear_market():
    offer = normalize_offer(FIXED_OFFER)
    assert offer["electricity"]["monthly_fee"] == offer["gas"]["monthly_fee"] == 10
    (entry,) = evaluate_offers([offer], analyse(**TELEMETRY))
    assert entry["problem"] is None
    assert entry["result"]["annual"]["delta"] < -100
    assert len(entry["result"]["forecast"]) == 6


def test_all_in_offer_is_used_as_it_is():
    raw = {
        "name": "All in",
        "electricity": {"price": 0.30, "monthly_fee": 12, "all_in": True, "tax_included": True},
    }
    result = analyse(**TELEMETRY)
    simulated = simulate(result, offer=normalize_offer(raw))
    assert simulated["annual"]["electricity"] == pytest.approx(
        result["annual_forecast"]["kwh"] * 0.30 + 144, abs=0.5
    )
    assert simulated["annual"]["gas"] == result["annual_forecast"]["gas"]


def test_offer_with_band_prices_and_gas_in_another_unit():
    result = analyse(**TELEMETRY)
    whole = {"all_in": True, "tax_included": True}
    offer = normalize_offer(
        {
            "name": "Bands",
            "electricity": {**whole, "band_prices": {"Peak": 0.4, "Night": 0.2}},
            "gas": {**whole, "price": 0.1, "unit": "kWh"},
        }
    )
    simulated = simulate(result, offer=offer)
    shares = simulated["band_shares"]
    expected = 0.4 * shares["Peak"] + 0.3 * shares["Shoulder"] + 0.2 * shares["Night"]
    assert simulated["electricity_price"] == pytest.approx(expected, abs=1e-3)
    assert simulated["gas_price"] == pytest.approx(1.06, abs=1e-3)


def test_offers_that_cannot_be_compared_say_why():
    raw = [
        {**b, "electricity": {**b["electricity"], "market_price_average": None}}
        for b in raw_bills()
    ]
    indexed = normalize_offer({"name": "A", "electricity": {"spread": 0.01}})
    gas = normalize_offer({"name": "B", "gas": {"spread": 0.01}})
    fine = normalize_offer(FIXED_OFFER)
    entries = evaluate_offers([indexed, gas, fine], analyse(raw))
    assert [entry["problem"] for entry in entries] == [
        None,
        "market_price_missing",
        "gas_market_price_missing",
    ]
    only_gas = compute_analytics([normalize_bill(GAS_ONLY_KWH)], today=TODAY)
    assert evaluate_offers([indexed], only_gas)[0]["problem"] == "offer_for_a_service_not_used"


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        (None, "offer_not_an_object"),
        ({"name": "x"}, "offer_without_prices"),
        ({"electricity": {"pricing_type": "fixed"}}, "offer_without_electricity_price"),
        ({"gas": {"monthly_fee": 3}}, "offer_without_gas_price"),
        ({"gas": {"price": 3, "unit": "bottle"}}, "unknown_gas_unit"),
    ],
)
def test_offers_that_cannot_be_used(raw, key):
    with pytest.raises(BillsError) as caught:
        normalize_offer(raw)
    assert caught.value.key == key


def test_average_temperature_of_a_day():
    # 8.5 hours at 20 °C, the rest at 18 °C.
    assert HEATING["average_c"] == pytest.approx(18.71)
    assert [slot["time"] for slot in HEATING["slots"]] == ["06:30", "09:00", "17:30"]
    assert schedule_metrics([{"time": "x"}, None])["average_c"] is None


def test_small_summer_bill_does_not_set_the_gas_price():
    summer = {
        "invoice_number": "S",
        "period_start": "2026-12-01",
        "period_end": "2027-01-31",
        "total": 60,
        "gas": {"total": 60, "quantity": 10, "fixed_cost": 22, "vat_percent": 20},
    }
    assert analyse([*raw_bills(), summer])["tariff"]["gas"]["variable"] == pytest.approx(
        1.6133, abs=1e-3
    )


# --- The own tariff, typed in as an offer, costs the same ------------------


def tariff_bill(share: float, *, printed: bool = True, spread: float | None = None):
    """Return a bill whose network and levies are the given share of the variable price.

    VAT 20%, 0.30 a kWh and 1.20 a m³ before VAT, 10 a month of supplier fee, 6 of network fee.
    """
    own, own_gas = 0.30 * (1 - share), 1.20 * (1 - share)
    electricity = {
        "total": round(1.2 * (0.30 * 1000 + 32), 2),
        "kwh": 1000,
        "fixed_cost": 32,
        "supplier_fixed_cost": 20,
        "vat_percent": 20,
    }
    gas = {
        "total": round(1.2 * (1.20 * 120 + 32), 2),
        "quantity": 120,
        "fixed_cost": 32,
        "supplier_fixed_cost": 20,
        "vat_percent": 20,
    }
    if spread is not None:
        electricity |= {"market_price_average": own - spread, "market_spread": spread}
        gas |= {"market_price_average": own_gas - spread, "market_spread": spread}
    elif printed:
        electricity["energy_price"], gas["energy_price"] = own, own_gas
    bill = {
        "invoice_number": "T1",
        "period_start": "2026-10-01",
        "period_end": "2026-11-30",
        "electricity": electricity,
        "gas": gas,
    }
    return bill, own, own_gas


def own_offer(**terms):
    return normalize_offer(
        {"name": "Mine", **{k: {"monthly_fee": 10, **v} for k, v in terms.items()}}
    )


@pytest.mark.parametrize("share", [0.1, 0.35, 0.65, 0.85])
def test_own_fixed_tariff_saves_nothing(share):
    bill, own, own_gas = tariff_bill(share)
    simulated = simulate(
        analyse([bill], bands=()),
        offer=own_offer(electricity={"price": own}, gas={"price": own_gas}),
    )
    assert not simulated["estimated"]
    assert simulated["annual"]["delta"] == pytest.approx(0, abs=0.5)


@pytest.mark.parametrize("share", [0.1, 0.65])
def test_own_indexed_tariff_saves_nothing_at_any_market_price(share):
    bill, *_ = tariff_bill(share, spread=0.02)
    for price in (0.05, 0.40):
        result = analyse([bill], bands=(), market_price=price, gas_market_price=price * 4)
        offer = own_offer(electricity={"spread": 0.02}, gas={"spread": 0.02})
        simulated = simulate(result, offer=offer)
        assert not simulated["estimated"]
        assert simulated["annual"]["delta"] == pytest.approx(0, abs=0.5)


def test_own_tariff_with_network_charges_typed_by_the_user():
    bill, own, own_gas = tariff_bill(0.7, printed=False)
    for service in ("electricity", "gas"):
        del bill[service]["supplier_fixed_cost"]
    config = {
        "electricity_network": 0.21,
        "electricity_network_monthly": 6,
        "gas_network": 0.84,
        "gas_network_monthly": 6,
    }
    simulated = simulate(
        analyse([bill], config, bands=()),
        offer=own_offer(electricity={"price": own}, gas={"price": own_gas}),
    )
    assert not simulated["estimated"]
    assert simulated["annual"]["delta"] == pytest.approx(0, abs=0.5)


def test_own_all_in_tariff_saves_nothing():
    bill, *_ = tariff_bill(0.6, printed=False)
    whole = {"all_in": True, "tax_included": True, "monthly_fee": 19.2}
    offer = own_offer(electricity={**whole, "price": 0.36}, gas={**whole, "price": 1.44})
    simulated = simulate(analyse([bill], bands=()), offer=offer)
    assert not simulated["estimated"]
    assert simulated["annual"]["delta"] == pytest.approx(0, abs=0.5)


def test_losses_that_the_offer_does_not_mention_are_those_of_the_bill():
    raw, energy, _ = tariff_bill(0.6)
    raw["electricity"]["loss_percent"] = 10
    result = analyse([raw])
    terms = {"pricing_type": "fixed", "price": energy, "yearly_fee": 0}
    costs = {
        losses: simulate(
            result,
            offer=normalize_offer({"name": "x", "electricity": {**terms, "loss_percent": losses}}),
        )
        for losses in (None, 10, 0)
    }
    assert costs[None]["annual"]["total"] == costs[10]["annual"]["total"]
    assert costs[0]["annual"]["total"] < costs[10]["annual"]["total"]
    assert [costs[losses]["estimated"] for losses in (None, 10, 0)] == [True, False, False]


def test_guessed_network_charges_are_called_an_estimate():
    offer = own_offer(electricity={"price": 0.1})
    nothing_printed, *_ = tariff_bill(0.6, printed=False)
    assert simulate(analyse([nothing_printed]), offer=offer)["estimated"]
    # A market price without the margin of the supplier is not enough.
    half, *_ = tariff_bill(0.6, spread=0.02)
    del half["electricity"]["market_spread"]
    assert simulate(analyse([half]), offer=offer)["estimated"]
    # Only the service on offer counts.
    printed, *_ = tariff_bill(0.6)
    del printed["gas"]["energy_price"]
    assert not simulate(analyse([printed]), offer=offer)["estimated"]


# --- Cycles that do not follow the calendar --------------------------------


def monthly_bills(count: int, day: int = 15, **electricity):
    start = date(2026, 12, day)
    out = []
    for back in range(count, 0, -1):
        first = add_months(start, -back)
        out.append(
            {
                "invoice_number": f"M{back}",
                "period_start": first.isoformat(),
                "period_end": (add_months(start, 1 - back) - timedelta(days=1)).isoformat(),
                "electricity": {"total": 90, "kwh": 300, **electricity},
            }
        )
    return out


@pytest.mark.parametrize("day", [1, 15, 28])
def test_cycles_from_the_middle_of_a_month_count_once(day):
    result = analyse(
        monthly_bills(12, day),
        bands=(),
        fees=[{"amount": 120}, {"amount": 60, "months": ["1", "7"]}],
        monthly_solar=dict.fromkeys(range(1, 13), 100.0),
        monthly_export=dict.fromkeys(range(1, 13), 40.0),
        solar_kwh=1200.0,
    )
    rows = result["forecast"]
    assert len(rows) == 12
    assert result["annual_forecast"]["fees"] == pytest.approx(180, abs=0.1)
    assert sum(row["solar_kwh"] for row in rows) == pytest.approx(1200, abs=2)
    assert sum(row["exported_kwh"] for row in rows) == pytest.approx(480, abs=2)
    assert result["annual_forecast"]["kwh"] == pytest.approx(3600, rel=0.02)


def test_months_without_bills_get_the_average_use():
    rows = analyse(monthly_bills(6), bands=())["forecast"]
    assert all(270 <= row["kwh"] <= 330 for row in rows)
    assert {row["method"] for row in rows} == {"same_months", "partly_average", "average"}


# --- Homes with several meters ---------------------------------------------


@pytest.mark.parametrize("known_by", ["supply_code", "user"])
def test_two_meters_add_up(known_by):
    codes = ("XX001E11111111", "XX001E22222222") if known_by == "supply_code" else ("", "")
    main = monthly_bills(
        12, 1, total=130, kwh=400, fixed_cost=10, vat_percent=0, supply_code=codes[0]
    )
    pump = monthly_bills(
        12, 1, total=31, kwh=130, fixed_cost=5, vat_percent=0, supply_code=codes[1]
    )
    for index, raw in enumerate(pump):
        raw["invoice_number"] += "-pump"
        if known_by == "user":  # the one saved second is the other meter
            (raw if index % 2 else main[index])["meter"] = "2"
    result = analyse([*main, *pump], bands=())
    assert result["annual_forecast"]["kwh"] == pytest.approx(6360, rel=0.01)
    assert result["annual_forecast"]["electricity"] == pytest.approx(12 * 161, rel=0.01)
    assert result["tariff"]["electricity"]["fixed_monthly"] == 15


def test_two_meters_cost_the_same_whoever_bills_first():
    """Without supply codes, issue dates, numbers and order of upload change nothing."""

    def meter(kwh, price, fixed, gas, gas_price):
        out = []
        for index, raw in enumerate(monthly_bills(12, 1)):
            season = 1.6 if index % 12 < 4 else 0.7
            used, burnt = round(kwh * season), round(gas * season)
            raw["electricity"] = {
                "total": round(used * price + fixed, 2),
                "kwh": used,
                "fixed_cost": fixed,
                "vat_percent": 0,
            }
            raw["gas"] = {
                "total": round(burnt * gas_price + fixed, 2),
                "quantity": burnt,
                "fixed_cost": fixed,
                "vat_percent": 0,
            }
            out.append(raw)
        return out

    home, garage = meter(300, 0.2, 10, 60, 1.0), meter(20, 1.0, 30, 9, 2.5)
    del garage[4]  # a bill that nobody uploaded
    offer = normalize_offer({"name": "x", "electricity": {"pricing_type": "fixed", "price": 0.1}})
    random = Random(7)

    def results():
        bills = []
        for raw in [*home, *garage]:
            day = date.fromisoformat(raw["period_end"]) + timedelta(days=random.randint(1, 20))
            number = f"N{random.random()}"
            bills.append({**raw, "issue_date": day.isoformat(), "invoice_number": number})
        random.shuffle(bills)
        first: set[str] = set()
        for raw in bills:  # the second one uploaded for a month is the other meter
            raw["meter"] = "2" if raw["period_start"] in first else ""
            first.add(raw["period_start"])
        result = analyse(bills, bands=())
        year = result["annual_forecast"]
        return (
            year["kwh"],
            year["electricity"],
            year["gas_quantity"],
            year["gas"],
            simulate(result, offer=offer)["annual"]["total"],
        )

    found = {results() for _ in range(25)}
    assert len(found) == 1
    _, electricity, _, gas, _ = found.pop()
    paid = {
        service: sum(raw[service]["total"] for raw in [*home, *garage, garage[4]])
        for service in ("electricity", "gas")
    }
    assert electricity == pytest.approx(paid["electricity"], rel=0.03)
    assert gas == pytest.approx(paid["gas"], rel=0.03)


def test_the_last_month_billed_in_another_order_keeps_the_prices():
    home = monthly_bills(12, 1, total=60, kwh=300, fixed_cost=0, vat_percent=0)
    garage = monthly_bills(12, 1, total=50, kwh=20, fixed_cost=30, vat_percent=0)
    for index, (one, other) in enumerate(zip(home, garage, strict=True)):
        last = index == 11
        one |= {"meter": "2" if last else "", "issue_date": f"2026-12-{20 if last else 10}"}
        other |= {"meter": "" if last else "2", "issue_date": f"2026-12-{10 if last else 20}"}
        other["invoice_number"] += "-garage"
    result = analyse([*home, *garage], bands=())
    assert result["annual_forecast"]["electricity"] == pytest.approx(1320, rel=0.01)


def test_changing_supplier_is_not_a_second_meter():
    bills = monthly_bills(12, 1)
    for index, raw in enumerate(bills):
        raw["supplier"] = "Old" if index < 7 else "New"
    result = analyse(bills, bands=())
    assert result["annual_forecast"]["kwh"] == pytest.approx(3600, rel=0.01)


def test_a_closed_meter_is_forgotten():
    closed = monthly_bills(12, 1)[:6]
    for raw in closed:
        raw |= {"invoice_number": raw["invoice_number"] + "-closed", "meter": "2"}
    result = analyse([*monthly_bills(12, 1), *closed], bands=())
    assert result["annual_forecast"]["kwh"] == pytest.approx(3600, rel=0.01)


def test_a_correction_counts_instead_of_the_first_bill():
    bills = monthly_bills(12, 1)
    wrong = {**bills[-1], "issue_date": "2026-12-05"}
    right = {
        **wrong,
        "invoice_number": "M1-bis",
        "issue_date": "2026-12-20",
        "electricity": {"total": 60, "kwh": 200},
    }
    result = analyse([*bills[:-1], right, wrong], bands=())
    assert result["annual_forecast"]["kwh"] == pytest.approx(3500, rel=0.01)
    assert result["annual_forecast"]["electricity"] == pytest.approx(1050, rel=0.01)
    assert result["rolling_12m"]["kwh"] == 11 * 300 + 200
    assert result["rolling_12m"]["total"] == 11 * 90 + 60
    assert result["replaced_bills"] == [normalize_bill(wrong)["id"]]


@pytest.mark.parametrize(
    ("kwh", "total", "year_kwh", "year_total"),
    [
        (3650, 1100, 3650, 1100),  # the whole year again
        (120, 40, 3720, 1120),  # only what the monthly bills left out
    ],
)
def test_a_yearly_settlement_does_not_double(kwh, total, year_kwh, year_total):
    bills = [{**raw, "issue_date": raw["period_end"]} for raw in monthly_bills(12, 1)]
    settlement = {
        "invoice_number": "Y1",
        "period_start": "2025-12-01",
        "period_end": "2026-11-30",
        "issue_date": "2026-12-20",
        "electricity": {"total": total, "kwh": kwh},
    }
    result = analyse([*bills, settlement], bands=())
    assert result["rolling_12m"]["kwh"] == year_kwh
    assert result["rolling_12m"]["total"] == year_total
    assert result["annual_forecast"]["kwh"] == pytest.approx(year_kwh, rel=0.02)
    assert result["annual_forecast"]["electricity"] == pytest.approx(year_total, rel=0.02)
    assert len(result["forecast"]) == 12, "the bills are still monthly"


def test_correcting_one_service_keeps_the_other():
    (raw,) = raw_bills()[2:3]
    fix = {
        "invoice_number": "FIX",
        "period_start": raw["period_start"],
        "period_end": raw["period_end"],
        "issue_date": "2026-12-28",
        "gas": {**raw["gas"], "total": 100, "quantity": 80},
    }
    result = analyse([raw, fix])
    assert result["rolling_12m"]["gas"] == 100
    assert result["rolling_12m"]["electricity"] == raw["electricity"]["total"]
    assert result["replaced_bills"] == []


def test_a_month_without_its_gas_bill_is_not_a_month_without_gas():
    gas = [
        {
            "invoice_number": f"G{month}",
            "period_start": date(2026, month, 1).isoformat(),
            "period_end": (add_months(date(2026, month, 1), 1) - timedelta(days=1)).isoformat(),
            "gas": {"total": 40, "quantity": 30 if 5 <= month <= 9 else 150},
        }
        for month in range(1, 11)
    ]
    result = analyse([*monthly_bills(12, 1), *gas], bands=())
    assert result["forecast"][0]["base_gas"] == 30


def test_solar_savings_leave_the_fixed_costs_out():
    bills = monthly_bills(12, 1, total=100, kwh=300, fixed_cost=40, vat_percent=0)
    result = analyse(bills, bands=(), solar_kwh=1000.0, exported_kwh=0.0)
    assert result["solar_12m"]["savings"] == pytest.approx(200)
