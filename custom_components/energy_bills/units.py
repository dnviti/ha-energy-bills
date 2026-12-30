"""Units of prices and gas quantities found on bills and sensors."""

from __future__ import annotations

from typing import Final

from .errors import BillsError

KWH: Final = "kWh"
CUBIC_METERS: Final = "m³"
GAS_UNITS: Final = (CUBIC_METERS, KWH)

# Typical natural gas, used only when no bill prints its own conversion.
DEFAULT_KWH_PER_M3: Final = 10.6

_ENERGY: Final = {
    "wh": 0.001,
    "kwh": 1.0,
    "mwh": 1000.0,
    "gwh": 1_000_000.0,
    "mj": 1 / 3.6,
    "gj": 1000 / 3.6,
    "therm": 29.3071,
    "therms": 29.3071,
    "thm": 29.3071,
    "dth": 293.071,
    "dekatherm": 293.071,
    "dekatherms": 293.071,
    "mmbtu": 293.071,
}
_VOLUME: Final = {
    "m³": 1.0,
    "m3": 1.0,
    "nm³": 1.0,
    "nm3": 1.0,
    "sm³": 1.0,
    "sm3": 1.0,
    "smc": 1.0,
    "l": 0.001,
    "ft³": 0.0283168,
    "ft3": 0.0283168,
    "cf": 0.0283168,
    "ccf": 2.83168,
    "mcf": 28.3168,
}
# Symbols of price sensors, and the currencies that use them.
_SYMBOLS: Final = {
    "€": ("EUR",),
    "£": ("GBP",),
    "$": ("USD", "AUD", "CAD", "NZD", "SGD", "HKD", "TWD", "MXN", "BRL", "ARS", "CLP", "COP"),
    "r$": ("BRL",),
    "a$": ("AUD",),
    "kr": ("SEK", "NOK", "DKK", "ISK"),
    "kr.": ("SEK", "NOK", "DKK", "ISK"),
    "fr.": ("CHF",),
    "zł": ("PLN",),
    "kč": ("CZK",),
    "ft": ("HUF",),
    "lei": ("RON",),
    "лв": ("BGN",),
    "₺": ("TRY",),
    "₴": ("UAH",),
    "¥": ("JPY", "CNY"),
    "₹": ("INR",),
    "₩": ("KRW",),
    "₪": ("ILS",),
    "r": ("ZAR",),
}
# Hundredths, and the currencies they belong to. Nothing: cents, which many have.
_MINOR_UNITS: Final[dict[str, tuple[str, ...]]] = {
    **dict.fromkeys(("c", "ct", "cts", "cent", "cents", "¢"), ()),
    **dict.fromkeys(("c€", "€c", "€ct", "ct€", "eurocent", "snt"), ("EUR",)),
    **dict.fromkeys(("p", "pence"), ("GBP",)),
    "öre": ("SEK",),
    "øre": ("NOK", "DKK"),
    "ore": ("SEK", "NOK", "DKK"),
    "gr": ("PLN",),
    "rp": ("CHF",),
    "rp.": ("CHF",),
}


def _base(unit: str) -> tuple[str, float] | None:
    """Return kWh or m³ and how many of them one unit is worth."""
    key = unit.strip().lower().replace(" ", "")
    if key in _ENERGY:
        return KWH, _ENERGY[key]
    if key in _VOLUME:
        return CUBIC_METERS, _VOLUME[key]
    return None


def gas_factor(unit: str, target: str, kwh_per_m3: float) -> float:
    """Return how many target units one unit of gas is worth."""
    if (base := _base(unit)) is None:
        raise BillsError("unknown_gas_unit", unit=unit)
    kind, factor = base
    if kind == target:
        return factor
    return factor * kwh_per_m3 if target == KWH else factor / kwh_per_m3


def _money(text: str, currency: str) -> float | None:
    """Return how many units of the home's currency the written one is worth, or None."""
    money = text.strip()
    if money.upper() == currency or currency in _SYMBOLS.get(money.lower(), ()):
        return 1.0
    owners = _MINOR_UNITS.get(money.lower())
    if owners is not None and (not owners or currency in owners):
        return 0.01
    return None


def price_per_unit(
    value: float,
    unit: str | None,
    currency: str,
    target: str = KWH,
    kwh_per_m3: float = DEFAULT_KWH_PER_M3,
) -> float | None:
    """Convert a price such as 95 EUR/MWh or 12 ct/kWh into currency per target unit.

    What is missing in the unit is read as the currency of the home and the target unit.
    Another currency or an unknown unit gives None.
    """
    money, _, per = (unit or "").partition("/")
    if money.strip():
        if (worth := _money(money, currency)) is None:
            return None
        value *= worth
    if not per.strip():
        return value
    if (base := _base(per)) is None:
        return None
    kind, factor = base
    price = value / factor
    if kind == target:
        return price
    return price / kwh_per_m3 if target == KWH else price * kwh_per_m3
