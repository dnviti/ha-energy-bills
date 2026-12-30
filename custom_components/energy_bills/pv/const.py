"""Constants of the solar planner."""

from __future__ import annotations

from typing import Final

DAYS: Final = 365
HOURS: Final = DAYS * 24

CONF_PLANNER: Final = "pv_planner"
SUBENTRY_ARRAY: Final = "pv_array"
SUBENTRY_BATTERY: Final = "pv_battery"
SUBENTRY_LOAD: Final = "pv_load"

CONF_NAME: Final = "name"
CONF_KWP: Final = "kwp"
CONF_TILT: Final = "tilt"
CONF_AZIMUTH: Final = "azimuth"
CONF_LOSS: Final = "loss"
CONF_CAPACITY: Final = "capacity"
CONF_POWER: Final = "power"
CONF_EFFICIENCY: Final = "efficiency"
CONF_HEATING_KW: Final = "heating_kw"
CONF_COOLING_KW: Final = "cooling_kw"
CONF_COST: Final = "cost"

CONF_ELECTRICITY_PRICE: Final = "electricity_price"
CONF_EXPORT_PRICE: Final = "export_price"
CONF_ANNUAL_CONSUMPTION: Final = "annual_consumption"
CONF_EV_ENTITY: Final = "ev_entity"
CONF_INVERTER_KW: Final = "inverter_kw"
CONF_EXPORT_LIMIT_KW: Final = "export_limit_kw"
CONF_FUEL_UNIT: Final = "fuel_unit"
CONF_FUEL_YEARLY: Final = "fuel_yearly"
CONF_FUEL_PRICE: Final = "fuel_price"
CONF_FUEL_KWH_PER_UNIT: Final = "fuel_kwh_per_unit"
CONF_FUEL_HEATING_SHARE: Final = "fuel_heating_share"
CONF_COST_PER_KWP: Final = "cost_per_kwp"
CONF_COST_PER_BATTERY_KWH: Final = "cost_per_battery_kwh"
CONF_COST_PER_HEAT_PUMP_KW: Final = "cost_per_heat_pump_kw"
CONF_FIXED_COST: Final = "fixed_cost"
CONF_TAX_CREDIT_PERCENT: Final = "tax_credit_percent"
CONF_TAX_CREDIT_YEARS: Final = "tax_credit_years"
CONF_DISCOUNT_RATE: Final = "discount_rate"
CONF_HORIZON_YEARS: Final = "horizon_years"
CONF_EV_KWH_PER_100KM: Final = "ev_kwh_per_100km"
CONF_CAR_FUEL_PER_100KM: Final = "car_fuel_per_100km"
CONF_MANUAL_YIELDS: Final = "manual_yields"

DEFAULT_TILT: Final = 30
DEFAULT_LOSS: Final = 14.0
DEFAULT_EFFICIENCY: Final = 90.0

# Same in every country.
DEFAULT_SETTINGS: Final[dict[str, float]] = {
    CONF_ANNUAL_CONSUMPTION: 3000.0,
    CONF_INVERTER_KW: 0.0,
    CONF_EXPORT_LIMIT_KW: 0.0,
    CONF_FUEL_HEATING_SHARE: 85.0,
    CONF_FIXED_COST: 0.0,
    CONF_TAX_CREDIT_PERCENT: 0.0,
    CONF_TAX_CREDIT_YEARS: 10,
    CONF_DISCOUNT_RATE: 0.0,
    CONF_HORIZON_YEARS: 20,
    CONF_EV_KWH_PER_100KM: 18.0,
    CONF_CAR_FUEL_PER_100KM: 0.0,
}

MONEY_KEYS: Final = (
    CONF_ELECTRICITY_PRICE,
    CONF_EXPORT_PRICE,
    CONF_COST_PER_KWP,
    CONF_COST_PER_BATTERY_KWH,
    CONF_COST_PER_HEAT_PUMP_KW,
)
# Round starting points. In any other currency they start at zero and the card asks for them.
DEFAULT_MONEY: Final[dict[str, tuple[float, ...]]] = {
    "EUR": (0.30, 0.06, 1400.0, 500.0, 700.0),
    "USD": (0.17, 0.05, 2700.0, 800.0, 900.0),
    "GBP": (0.27, 0.12, 1500.0, 500.0, 700.0),
    "CHF": (0.29, 0.10, 2000.0, 700.0, 900.0),
}
