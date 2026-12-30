"""Normal form of bills, units, bands and text of PDFs."""

from datetime import date, datetime
import re

import pytest
from samples import BANDS, GAS_ONLY_KWH, WATER, make_pdf, raw_bills

from custom_components.energy_bills.bands import build_week, current_band
from custom_components.energy_bills.errors import BillsError
from custom_components.energy_bills.models import (
    check_dates,
    document_id,
    has_energy,
    is_same_bill,
    latest_kwh_per_m3,
    normalize_bill,
    parse_date,
    parse_float,
    with_gas_unit,
)
from custom_components.energy_bills.pdf_extractor import extract_text
from custom_components.energy_bills.units import price_per_unit


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("1.084,35 €", 1084.35),
        ("$1,084.35", 1084.35),
        ("0,350100 €/", 0.3501),
        ("1234.56", 1234.56),
        ("1.234.567", 1234567),
        ("-12,5", -12.5),
        ("kr. 90", 90),
        ("none", 0),
        (None, 0),
        (True, 0),
    ],
)
def test_numbers(text, number):
    assert parse_float(text) == pytest.approx(number)


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("2026-12-04", "2026-12-04"),
        ("2026-12-04T10:00:00", "2026-12-04"),
        ("25.02.2025", "2025-02-25"),
        ("04.12.26", "2026-12-04"),
        ("31/01/2025", "2025-01-31"),
        ("01/31/2025", "2025-01-31"),
        ("04/12/2026", None),  # April or December
        ("31.02.2025", None),
        (date(2026, 1, 2), "2026-01-02"),
        ("", None),
    ],
)
def test_dates(text, day):
    assert parse_date(text) == day


def test_bill_totals_and_services():
    bill = normalize_bill(
        {
            **raw_bills()[1],
            "total": 950.0,
            "other_services": [
                {"type": "Water", "total": "32,00"},
                {"type": "lawn", "name": "Garden", "total": 0},
                "broken",
            ],
        }
    )
    assert bill["id"].startswith("inv_inv102_")
    assert bill["billing_months"] == 2
    assert (bill["total"], bill["energy_total"], bill["other_services_total"]) == (950, 918, 32)
    assert [s["type"] for s in bill["other_services"]] == ["water"]
    assert bill["parts_difference"] == 0
    assert bill["fees_total"] == 18
    assert normalize_bill(bill) == bill


def test_parts_that_do_not_add_up_are_reported():
    assert normalize_bill({**raw_bills()[0], "total": 500})["parts_difference"] == 80


def test_total_from_the_parts_when_nothing_is_due():
    assert normalize_bill({**raw_bills()[0], "total": -15})["total"] == 420


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ([], "bill_not_an_object"),
        ({"total": 5}, "bill_without_dates"),
        ({"issue_date": "2026-01-01"}, "bill_without_amounts"),
        (
            {"issue_date": "2026-01-01", "gas": {"quantity": 3, "unit": "bottles"}},
            "unknown_gas_unit",
        ),
    ],
)
def test_bills_that_cannot_be_used(raw, key):
    with pytest.raises(BillsError) as caught:
        normalize_bill(raw)
    assert caught.value.key == key


def test_gas_is_converted_with_the_factor_on_the_bill():
    bill = normalize_bill(GAS_ONLY_KWH)
    assert latest_kwh_per_m3([bill]) == 11
    gas = with_gas_unit(bill, "m³", 10)["gas"]
    assert (gas["quantity"], gas["unit"], gas["printed_quantity"]) == (100, "m³", 1100)
    assert gas["energy_price"] == pytest.approx(0.55)
    assert gas["all_in_price"] == pytest.approx(1.1)
    assert with_gas_unit(bill, "kWh", 10)["gas"]["quantity"] == 1100


def test_gas_in_therms_uses_the_usual_factor():
    raw = {**GAS_ONLY_KWH, "gas": {"total": 90, "quantity": 30, "unit": "therms"}}
    gas = with_gas_unit(normalize_bill(raw), "kWh", 10.6)["gas"]
    assert gas["quantity"] == pytest.approx(879.21, abs=0.01)


def test_other_bills_are_not_energy():
    assert not has_energy(normalize_bill(WATER))


@pytest.mark.parametrize(
    ("value", "unit", "currency", "target", "price"),
    [
        (95, "EUR/MWh", "EUR", "kWh", 0.095),
        (12.5, "ct/kWh", "EUR", "kWh", 0.125),
        (24, "p/kWh", "GBP", "kWh", 0.24),
        (0.2, "€/kWh", "EUR", "kWh", 0.2),
        (0.2, None, "EUR", "kWh", 0.2),
        (40, "EUR/MWh", "EUR", "m³", 0.4),
        (0.5, "EUR/m³", "EUR", "kWh", 0.05),
        (3, "EUR/car", "EUR", "kWh", None),
        (15, "ct", "EUR", "kWh", 0.15),
        (0.2, "EUR", "EUR", "kWh", 0.2),
        (90, "öre/kWh", "SEK", "kWh", 0.9),
        (95, "EUR/MWh", "SEK", "kWh", None),  # not the currency of the home
        (24, "p/kWh", "EUR", "kWh", None),
        (3, "points/kWh", "EUR", "kWh", None),
    ],
)
def test_price_units(value, unit, currency, target, price):
    assert price_per_unit(value, unit, currency, target, 10) == (price and pytest.approx(price))


def test_week_of_bands():
    week = build_week(BANDS)
    assert [week[0][h] for h in (3, 7, 8, 18, 19, 23)] == [
        "Night",
        "Shoulder",
        "Peak",
        "Peak",
        "Shoulder",
        "Night",
    ]
    assert week[5][12] == "Shoulder"
    assert set(week[6]) == {"Night"}
    assert build_week([]) == []


def test_period_over_midnight_and_at_half_past():
    bands = [
        {"name": "Cheap", "periods": [{"days": ["fri"], "start": "23:30:00", "end": "05:30:00"}]},
        {"name": "Usual"},
    ]
    week = build_week(bands)
    assert week[4][23] == "Cheap"
    assert [week[5][h] for h in (0, 4, 5)] == ["Cheap", "Cheap", "Usual"]
    assert week[4][0] == "Usual"
    assert current_band(bands, datetime(2026, 1, 2, 23, 29)) == "Usual"
    assert current_band(bands, datetime(2026, 1, 3, 5, 29)) == "Cheap"
    assert current_band([], datetime(2026, 1, 3)) is None


def test_text_of_a_pdf():
    text, pages = extract_text(make_pdf(["Example Energy", "Total 420.00"]))
    assert pages == 1
    assert "PAGE 1/1" in text
    assert "Total 420.00" in text


def test_long_pdf_keeps_beginning_and_end():
    pdf = make_pdf([f"line {n}" for n in range(300)])
    text, _ = extract_text(pdf, max_chars=500)
    assert len(text) == 500
    assert "line 0" in text
    assert text.endswith("line 299")


@pytest.mark.parametrize(
    ("content", "key"),
    [(b"", "pdf_empty"), (b"hello", "pdf_invalid"), (make_pdf([]), "pdf_no_text")],
)
def test_pdfs_that_cannot_be_read(content, key):
    with pytest.raises(BillsError) as caught:
        extract_text(content)
    assert caught.value.key == key


def test_every_document_has_its_own_id():
    names = ["Нічний", "Φθηνό", "夜间", "Night", "night "]
    ids = [document_id(name, "Supplier", name) for name in names]
    assert len(set(ids)) == 4
    assert ids[3] == ids[4]
    period = {"supplier": "Same", "period_start": "2026-01-01", "period_end": "2026-01-31"}
    power = normalize_bill({**period, "electricity": {"total": 10, "kwh": 30}})
    gas = normalize_bill({**period, "gas": {"total": 10, "quantity": 30}})
    assert power["id"] != gas["id"]
    assert not is_same_bill(power, gas)
    assert is_same_bill(power, normalize_bill({**period, "electricity": {"total": 11, "kwh": 3}}))


def test_long_and_odd_numbers_make_a_usable_id():
    number = "9" * 300 + "/ü"
    first = normalize_bill({**raw_bills()[0], "invoice_number": number})
    second = normalize_bill({**raw_bills()[0], "invoice_number": number + "1"})
    assert first["id"] != second["id"]
    assert len(first["id"]) <= 100
    assert re.fullmatch(r"[\w-]+", first["id"], re.ASCII)
    assert normalize_bill(first)["id"] == first["id"]
    assert len(normalize_bill({**raw_bills()[0], "id": "x" * 500})["id"]) == 100


@pytest.mark.parametrize(
    ("start", "end"),
    [("2026-10-01", "9999-12-31"), ("2024-01-01", "2026-01-31"), ("1926-10-01", "1926-11-30")],
)
def test_periods_that_no_bill_has(start, end):
    bill = normalize_bill({**raw_bills()[0], "period_start": start, "period_end": end})
    with pytest.raises(BillsError) as caught:
        check_dates(bill, date(2027, 12, 31))
    assert caught.value.key == "bill_dates_unlikely"
