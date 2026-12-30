"""Invented bills, offers and answers of the models."""

from __future__ import annotations

import json
from typing import Any

BANDS = [
    {
        "name": "Peak",
        "periods": [
            {
                "days": ["mon", "tue", "wed", "thu", "fri"],
                "start": "08:00:00",
                "end": "19:00:00",
            }
        ],
    },
    {
        "name": "Shoulder",
        "periods": [
            {"days": ["mon", "tue", "wed", "thu", "fri"], "start": "07:00:00", "end": "08:00:00"},
            {"days": ["mon", "tue", "wed", "thu", "fri"], "start": "19:00:00", "end": "23:00:00"},
            {"days": ["sat"], "start": "07:00:00", "end": "23:00:00"},
        ],
    },
    {"name": "Night"},
]

FEE = {"name": "TV licence", "amount": 90.0, "months": ["1", "3", "5", "7", "9"]}


def raw_bills() -> list[dict[str, Any]]:
    """Return two-month bills of an invented supplier, electricity and gas together."""
    return [
        {
            "invoice_number": "INV101",
            "supplier": "Example Energy",
            "issue_date": "2025-12-05",
            "due_date": "2025-12-30",
            "period_start": "2025-10-01",
            "period_end": "2025-11-30",
            "total": 420.0,
            "electricity": {
                "total": 300.0,
                "kwh": 1000,
                "bands": {"Peak": 250, "Shoulder": 250, "Night": 500},
                "fixed_cost": 24.0,
                "capacity_cost": 24.0,
                "vat_percent": 10,
                "loss_percent": 10,
                "market_price_average": 0.13,
                "offer_expiry": "2026-03-16",
                "monthly_kwh": {"2025-10": 450, "2025-11": 550},
            },
            "gas": {
                "total": 120.0,
                "quantity": 100,
                "unit": "m³",
                "fixed_cost": 22.0,
                "vat_percent": 20,
                "consumption_price": 0.75,
                "monthly_quantity": {"2025-10": 30, "2025-11": 70},
            },
        },
        {
            "invoice_number": "INV102",
            "supplier": "Example Energy",
            "issue_date": "2026-02-10",
            "due_date": "2026-03-02",
            "period_start": "2025-12-01",
            "period_end": "2026-01-31",
            "total": 918.0,
            "fees": [{"name": "TV licence", "amount": 18.0}],
            "electricity": {
                "total": 450.0,
                "kwh": 1500,
                "fixed_cost": 24.0,
                "capacity_cost": 24.0,
                "vat_percent": 10,
                "loss_percent": 10,
                "market_price_average": 0.14,
                "monthly_kwh": {"2025-12": 800, "2026-01": 700},
            },
            "gas": {
                "total": 450.0,
                "quantity": 400,
                "unit": "m³",
                "fixed_cost": 22.0,
                "vat_percent": 20,
                "consumption_price": 0.80,
                "monthly_quantity": {"2025-12": 190, "2026-01": 210},
            },
        },
        {
            "invoice_number": "INV103",
            "supplier": "Example Energy",
            "issue_date": "2026-12-04",
            "due_date": "2026-12-30",
            "period_start": "2026-10-01",
            "period_end": "2026-11-30",
            "total": 620.0,
            "electricity": {
                "total": 400.0,
                "kwh": 1000,
                "fixed_cost": 24.0,
                "capacity_cost": 24.0,
                "vat_percent": 10,
                "loss_percent": 10,
                "market_price_average": 0.22,
                "offer_name": "Example Flex",
                "offer_expiry": "2026-03-16",
                "monthly_kwh": {"2026-10": 480, "2026-11": 520},
            },
            "gas": {
                "total": 220.0,
                "quantity": 120,
                "unit": "m³",
                "fixed_cost": 22.0,
                "vat_percent": 20,
                "consumption_price": 1.30,
                "offer_expiry": "2026-03-16",
                "monthly_quantity": {"2026-10": 40, "2026-11": 80},
            },
        },
    ]


FIXED_OFFER = {
    "supplier": "Sample Power",
    "name": "Fixed 12",
    "duration_months": 12,
    "electricity": {"pricing_type": "fixed", "price": 0.13, "loss_percent": 10, "yearly_fee": 120},
    "gas": {"pricing_type": "fixed", "price": 0.45, "yearly_fee": 120},
}

# A single-fuel bill in kWh with a separate conversion, as in other countries.
GAS_ONLY_KWH = {
    "invoice_number": "G-1",
    "supplier": "Sample Gas",
    "period_start": "2026-01-01",
    "period_end": "2026-01-31",
    "total": 110.0,
    "gas": {
        "total": 110.0,
        "quantity": 1100,
        "unit": "kWh",
        "kwh_per_m3": 11,
        "energy_price": 0.05,
    },
}

WATER = {
    "invoice_number": "W-1",
    "supplier": "Sample Water",
    "period_start": "2026-07-01",
    "period_end": "2026-12-31",
    "total": 96.4,
    "other_services": [
        {"type": "water", "name": "Drinking water", "total": 96.4, "quantity": 60, "unit": "m³"}
    ],
}


def chat(content: Any) -> dict[str, Any]:
    """Return the answer of a chat completions API."""
    if isinstance(content, dict):
        content = json.dumps(content)
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def make_pdf(lines: list[str]) -> bytes:
    """Return a small valid PDF with one page of text."""
    text = "\n".join(f"({line}) Tj T*" for line in lines)
    stream = f"BT /F1 11 Tf 14 TL 50 780 Td\n{text}\nET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        start,
    )
    return bytes(out)
