"""
VPP Optimization Engine — Linear dispatch solver using PuLP.

Minimizes grid import cost under a simulated Rajasthan time-of-use (TOU) tariff
while respecting battery state-of-charge (SOC) and campus load balance constraints.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pulp import LpMinimize, LpProblem, LpStatus, LpVariable, value

# Rajasthan-inspired TOU tariff (INR per kWh) — illustrative MVP values
TARIFF_BANDS: list[dict[str, Any]] = [
    {"name": "off_peak", "start_hour": 0, "end_hour": 6, "rate_inr": 4.5},
    {"name": "shoulder", "start_hour": 6, "end_hour": 17, "rate_inr": 7.25},
    {"name": "peak", "start_hour": 17, "end_hour": 22, "rate_inr": 11.0},
    {"name": "off_peak_late", "start_hour": 22, "end_hour": 24, "rate_inr": 5.0},
]

BATTERY_CAPACITY_KWH = 100.0
MAX_CHARGE_KW = 25.0
MAX_DISCHARGE_KW = 25.0
MIN_SOC_PERCENT = 15.0
MAX_SOC_PERCENT = 95.0
INTERVAL_HOURS = 5.0 / 3600.0  # 5-second control interval expressed in hours


def get_current_tariff(hour: int | None = None) -> dict[str, Any]:
    """Return the active TOU tariff band for the given hour (UTC by default)."""
    if hour is None:
        hour = datetime.now(timezone.utc).hour

    for band in TARIFF_BANDS:
        if band["start_hour"] <= hour < band["end_hour"]:
            return band

    return TARIFF_BANDS[0]


def _derive_recommendation(
    charge_kw: float,
    discharge_kw: float,
    grid_import_kw: float,
    tariff_band: dict[str, Any],
    net_renewable_kw: float,
    load_kw: float,
) -> tuple[str, str]:
    """Map solver outputs to a human-readable action and rationale."""
    tolerance = 0.05

    if charge_kw > tolerance:
        return (
            "CHARGE",
            f"Grid tariff is {tariff_band['name'].replace('_', ' ')} "
            f"at ₹{tariff_band['rate_inr']:.2f}/kWh — store excess renewable energy.",
        )

    if discharge_kw > tolerance:
        return (
            "DISCHARGE",
            f"Peak demand or high tariff ({tariff_band['name'].replace('_', ' ')}) — "
            "offset campus load from battery storage.",
        )

    if net_renewable_kw >= load_kw and grid_import_kw <= tolerance:
        return (
            "IDLE",
            "Campus load is fully served by on-site solar and wind generation.",
        )

    return (
        "IDLE",
        f"Balanced operation under {tariff_band['name'].replace('_', ' ')} tariff — "
        "no battery cycling required.",
    )


def calculate_optimal_dispatch(
    solar: float,
    wind: float,
    load: float,
    battery_soc: float,
    hour: int | None = None,
) -> dict[str, Any]:
    """
    Run a linear program to minimize grid import cost for the next control interval.

    Parameters
    ----------
    solar : float
        Instantaneous solar output in kW (0–50).
    wind : float
        Instantaneous wind output in kW (0–10).
    load : float
        Campus electrical load in kW.
    battery_soc : float
        Battery state of charge as a percentage (0–100).
    hour : int, optional
        Hour of day (0–23) for tariff lookup; defaults to current UTC hour.

    Returns
    -------
    dict
        Recommended action, grid draw, battery flows, tariff metadata, and solver status.
    """
    tariff = get_current_tariff(hour)
    grid_rate = float(tariff["rate_inr"])

    solar_kw = max(0.0, min(float(solar), 50.0))
    wind_kw = max(0.0, min(float(wind), 10.0))
    load_kw = max(0.0, float(load))
    soc_percent = max(0.0, min(float(battery_soc), 100.0))

    renewable_kw = solar_kw + wind_kw
    soc_kwh = (soc_percent / 100.0) * BATTERY_CAPACITY_KWH
    min_soc_kwh = (MIN_SOC_PERCENT / 100.0) * BATTERY_CAPACITY_KWH
    max_soc_kwh = (MAX_SOC_PERCENT / 100.0) * BATTERY_CAPACITY_KWH

    # Decision variables (kW for power flows over the interval)
    grid_import = LpVariable("grid_import", lowBound=0, upBound=load_kw + MAX_CHARGE_KW)
    grid_export = LpVariable("grid_export", lowBound=0, upBound=renewable_kw)
    charge_kw = LpVariable("charge_kw", lowBound=0, upBound=MAX_CHARGE_KW)
    discharge_kw = LpVariable("discharge_kw", lowBound=0, upBound=MAX_DISCHARGE_KW)

    export_credit_rate = grid_rate * 0.8
    model = LpProblem("VPP_Dispatch_Optimization", LpMinimize)

    # Objective: minimize net grid cost; nudge battery use by tariff band
    if tariff["name"] in ("off_peak", "off_peak_late"):
        objective = grid_import * grid_rate - grid_export * export_credit_rate - charge_kw * 0.05
    elif tariff["name"] == "peak":
        objective = grid_import * grid_rate - grid_export * export_credit_rate + discharge_kw * 0.05
    else:
        objective = grid_import * grid_rate - grid_export * export_credit_rate

    model += objective, "Net_Grid_Cost_INR"

    # Energy balance: renewables + grid import + discharge = load + charge + grid export
    model += (
        renewable_kw + grid_import + discharge_kw == load_kw + charge_kw + grid_export,
        "Power_Balance",
    )

    # Battery SOC bounds over the control interval
    model += (
        soc_kwh + charge_kw * INTERVAL_HOURS - discharge_kw * INTERVAL_HOURS >= min_soc_kwh,
        "Min_SOC",
    )
    model += (
        soc_kwh + charge_kw * INTERVAL_HOURS - discharge_kw * INTERVAL_HOURS <= max_soc_kwh,
        "Max_SOC",
    )

    # Prevent simultaneous charge and discharge in the LP formulation
    model += charge_kw + discharge_kw <= MAX_CHARGE_KW, "No_Simultaneous_Flow"

    model.solve()

    solved_grid_import = max(0.0, value(grid_import) or 0.0)
    solved_grid_export = max(0.0, value(grid_export) or 0.0)
    solved_charge = max(0.0, value(charge_kw) or 0.0)
    solved_discharge = max(0.0, value(discharge_kw) or 0.0)
    net_grid_draw = solved_grid_import - solved_grid_export

    action, rationale = _derive_recommendation(
        solved_charge,
        solved_discharge,
        solved_grid_import,
        tariff,
        renewable_kw,
        load_kw,
    )

    projected_soc = soc_percent + (
        (solved_charge - solved_discharge) * INTERVAL_HOURS / BATTERY_CAPACITY_KWH * 100.0
    )
    projected_soc = max(0.0, min(100.0, projected_soc))

    return {
        "action": action,
        "recommendation": f"{action} Battery. {rationale}",
        "rationale": rationale,
        "grid_draw_kw": round(net_grid_draw, 3),
        "grid_import_kw": round(solved_grid_import, 3),
        "grid_export_kw": round(solved_grid_export, 3),
        "battery_charge_kw": round(solved_charge, 3),
        "battery_discharge_kw": round(solved_discharge, 3),
        "projected_battery_soc_percent": round(projected_soc, 2),
        "tariff_band": tariff["name"],
        "tariff_rate_inr_per_kwh": tariff["rate_inr"],
        "estimated_interval_cost_inr": round(solved_grid_import * grid_rate * INTERVAL_HOURS, 4),
        "solver_status": LpStatus[model.status],
        "renewable_generation_kw": round(renewable_kw, 3),
        "net_load_after_renewables_kw": round(max(0.0, load_kw - renewable_kw), 3),
    }
