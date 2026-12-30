"""Synthetic answers of PVGIS: right shape, invented numbers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import math
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

LATITUDE, LONGITUDE = 48.0, 11.0


def monthly_answer(year_max: int = 2023, database: str = "PVGIS-SARAH3") -> dict[str, Any]:
    """Return the JSON of PVcalc for 1 kWp without losses: 50 to 160 kWh a month."""
    return {
        "inputs": {
            "location": {"latitude": LATITUDE, "longitude": LONGITUDE, "elevation": 500.0},
            "meteo_data": {
                "radiation_db": database,
                "meteo_db": "ERA5",
                "year_min": 2005,
                "year_max": year_max,
                "use_horizon": True,
            },
        },
        "outputs": {
            "monthly": {
                "fixed": [
                    {
                        "month": month,
                        "E_d": 0.0,
                        "E_m": round(105 - 55 * math.cos(2 * math.pi * (month - 0.5) / 12), 2),
                        "H(i)_m": 0.0,
                        "SD_m": 0.0,
                    }
                    for month in range(1, 13)
                ]
            },
            "totals": {"fixed": {"E_y": 1260.0}},
        },
    }


def hourly_answer(year: int = 2023, database: str = "PVGIS-SARAH3") -> dict[str, Any]:
    """Return the JSON of seriescalc: the sun shines from 6 to 18 UTC, in watts."""
    start = datetime(year, 1, 1, tzinfo=UTC)
    rows = []
    for hour in range(8760):
        moment = start + timedelta(hours=hour)
        sun = max(0.0, math.sin(math.pi * (moment.hour - 6) / 12))
        rows.append(
            {
                "time": moment.strftime("%Y%m%d:%H10"),
                "P": round(600 * sun, 1),
                "G(i)": round(800 * sun, 1),
                "H_sun": 0.0,
                "T2m": round(10 - 10 * math.cos(2 * math.pi * hour / 8760) + 3 * sun, 2),
                "WS10m": 2.0,
                "Int": 0.0,
            }
        )
    return {
        "inputs": {"meteo_data": {"radiation_db": database, "year_min": year, "year_max": year}},
        "outputs": {"hourly": rows},
    }


@pytest.fixture(scope="session")
def pvgis_monthly() -> dict[str, Any]:
    """Return one PVcalc answer."""
    return monthly_answer()


@pytest.fixture(scope="session")
def pvgis_hourly() -> dict[str, Any]:
    """Return one seriescalc answer."""
    return hourly_answer()


@pytest.fixture
def pvgis(aioclient_mock, pvgis_monthly, pvgis_hourly):
    """Answer every call to PVGIS, and give access to the requests."""
    from custom_components.energy_bills.pv.pvgis import API_URL

    aioclient_mock.get(f"{API_URL}/PVcalc", json=pvgis_monthly)
    aioclient_mock.get(f"{API_URL}/seriescalc", json=pvgis_hourly)
    return aioclient_mock


def query(call: tuple) -> dict[str, str]:
    """Return the parameters of a recorded request."""
    return {key: values[0] for key, values in parse_qs(urlsplit(str(call[1])).query).items()}
