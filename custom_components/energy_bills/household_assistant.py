"""Tool for the Household Assistant integration, loaded only when that one is running."""

from __future__ import annotations

from datetime import date
from typing import Any, Final

from custom_components.household_assistant.tools import AssistantTool
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant

from .access import may_read
from .const import DOMAIN
from .errors import BillsError
from .models import parse_date

MAX_ROWS: Final = 60


def _day(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if (day := parse_date(value)) is None:
        raise BillsError("date_not_valid", value=value)
    return day


def _rows(bill: dict[str, Any]) -> list[dict[str, Any]]:
    """Return one row for each service of a bill."""
    period = {
        "supplier": bill["supplier"],
        "from": bill["period_start"],
        "to": bill["period_end"],
        "due_date": bill["due_date"],
    }
    electricity, gas = bill["electricity"], bill["gas"]
    rows = []
    if electricity["total"] or electricity["kwh"]:
        rows.append(
            {
                "service": "electricity",
                **period,
                "quantity": electricity["kwh"],
                "unit": "kWh",
                "total": electricity["total"],
                "average_price": electricity["all_in_price"],
            }
        )
    if gas["total"] or gas["quantity"]:
        rows.append(
            {
                "service": "gas",
                **period,
                "quantity": gas["quantity"],
                "unit": gas["unit"],
                "total": gas["total"],
                "average_price": gas["all_in_price"],
            }
        )
    rows += [
        {
            "service": item["type"],
            "name": item["name"],
            **period,
            "quantity": item["quantity"],
            "unit": item["unit"],
            "total": item["total"],
        }
        for item in bill["other_services"]
    ]
    return rows


async def _async_summary(
    hass: HomeAssistant, user: User, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Return bills, averages and forecast of every home the user can see."""
    start, end = _day(arguments.get("from")), _day(arguments.get("to"))
    homes = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        data = entry.runtime_data.data
        if not data["bills"] or not may_read(hass, user, entry):
            continue
        rows = [
            row
            for bill in data["bills"]
            if not (start and bill["period_end"] < start)
            and not (end and bill["period_start"] > end)
            for row in _rows(bill)
        ]
        analytics, missing = data["analytics"], []
        if len(rows) > MAX_ROWS:
            missing.append(f"Only the latest {MAX_ROWS} rows are shown.")
        if not rows:
            missing.append("There are no bills in this period.")
        latest = max(bill["period_end"] for bill in data["bills"])
        if end and end > latest:
            missing.append(
                f"The latest bill ends on {latest}: after that there is only a forecast."
            )
        year, upcoming = analytics["rolling_12m"], analytics["next_bill"]
        annual = analytics["annual_forecast"]
        homes.append(
            {
                "name": entry.title,
                "currency": data["currency"],
                "gas_unit": analytics["gas_unit"],
                "bills": rows[-MAX_ROWS:],
                "last_12_months": year if year["months_covered"] else None,
                "next_bill_estimate": {
                    key: upcoming[key]
                    for key in (
                        "period_start",
                        "period_end",
                        "total",
                        "electricity",
                        "gas",
                        "fees",
                        "kwh",
                        "gas_quantity",
                    )
                }
                if upcoming["period_start"]
                else None,
                "next_12_months_estimate": annual if annual["total"] else None,
                "contract": analytics["contract"],
                "missing": missing,
            }
        )
    if not homes:
        return {"homes": [], "missing": ["There are no archived bills, or you cannot read them."]}
    return {"homes": homes, "today": date.today().isoformat()}


async def async_get_tools(hass: HomeAssistant) -> list[AssistantTool]:
    """Return the tools of this integration."""
    day = {"type": "string", "description": "YYYY-MM-DD"}
    return [
        AssistantTool(
            name="energy_bills_summary",
            description=(
                "Archived electricity, gas, water and other utility bills, average costs of the"
                " last 12 months, estimate of the next bill and of the next year, expiry of the"
                " contract conditions. Without dates it returns every bill."
            ),
            parameters={
                "type": "object",
                "properties": {"from": day, "to": day},
                "required": [],
                "additionalProperties": False,
            },
            keywords=(
                "bill paid pay invoice gas electricity power water supplier last next due cost"
                " price forecast tariff contract"
                " bolletta bollette pagato pagare fattura luce corrente acqua fornitore ultima"
                " prossima scadenza costo prezzo previsione tariffa contratto"
            ),
            handler=_async_summary,
        )
    ]
