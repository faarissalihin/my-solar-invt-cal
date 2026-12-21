"""Minimal Streamlit foundation for the Malaysia Solar Investment Calculator.

Only three quick inputs are wired here. The full input sidebar, tabs and
sensitivity UI belong to the rest of Phase 2.
"""

from __future__ import annotations

import streamlit as st

from solar_calc.assumptions import (
    AssumptionValidationError,
    Registry,
    load_registry,
)
from solar_calc.engine import run_model

st.set_page_config(
    page_title="Malaysia Solar Investment Calculator",
    page_icon="☀️",
    layout="wide",
)

QUICK_INPUTS = {
    "ppa_tariff_rm_per_kwh": {"step": 0.01, "number_format": "%.2f"},
    "specific_yield_kwh_per_kwp_year": {"step": 10.0, "number_format": "%.0f"},
    "gearing_pct": {"step": 1.0, "number_format": "%.0f"},
}


def quick_input(
    registry: Registry,
    parameter_id: str,
    step: float,
    number_format: str,
) -> float:
    parameter = registry.by_id[parameter_id]
    return st.number_input(
        f"{parameter.label} ({parameter.unit})",
        min_value=parameter.min,
        max_value=parameter.max,
        value=parameter.default,
        step=step,
        format=number_format,
        help=parameter.note,
        key=parameter.id,
    )


def money_millions(value: float) -> str:
    return f"RM {value / 1_000_000:,.2f}m"


def percentage(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}%"


def times(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}x"


registry = load_registry()

st.title("Malaysia Solar Investment Calculator")
st.caption(
    "Pre-feasibility screening for a grid-connected solar farm selling under "
    "a flat-tariff PPA in Malaysia."
)
st.warning(
    "Phase 2 foundation: only three quick inputs are wired. The defaults are "
    "provisional synthetic values, not Malaysian market benchmarks."
)

with st.sidebar:
    st.header("Quick inputs")
    st.caption("These values are passed directly to the Phase 1 engine.")
    values = dict(registry.defaults)
    for parameter_id, settings in QUICK_INPUTS.items():
        values[parameter_id] = quick_input(
            registry, parameter_id, **settings
        )

try:
    result = run_model(values, registry)
except AssumptionValidationError as exc:
    st.error("Input validation failed: " + "; ".join(exc.errors))
    st.stop()

metrics = result.metrics
capital = result.capital

first_row = st.columns(3)
first_row[0].metric("Total project cost", money_millions(capital.total_project_cost_rm))
first_row[1].metric("Project NPV", money_millions(metrics.project_npv_rm))
first_row[2].metric("Project IRR", percentage(metrics.project_irr_pct))

second_row = st.columns(3)
second_row[0].metric("Equity IRR", percentage(metrics.equity_irr_pct))
second_row[1].metric("LCOE", f"RM {metrics.lcoe_rm_per_kwh:.4f}/kWh")
second_row[2].metric("Minimum DSCR", times(metrics.min_dscr))

if metrics.min_dscr is not None and metrics.min_dscr < values["dscr_covenant_x"]:
    st.warning(
        f"Minimum DSCR of {metrics.min_dscr:.2f}x is below the "
        f"{values['dscr_covenant_x']:.2f}x warning threshold. This is a warning "
        "only; any shortfall is funded by additional equity."
    )

hurdle = values["equity_hurdle_rate_pct"]
breakeven_parts: list[str] = []
if metrics.breakeven_tariff_npv_rm_per_kwh is not None:
    breakeven_parts.append(
        f"RM {metrics.breakeven_tariff_npv_rm_per_kwh:.4f}/kWh for project NPV = 0"
    )
if metrics.breakeven_tariff_equity_hurdle_rm_per_kwh is not None:
    breakeven_parts.append(
        f"RM {metrics.breakeven_tariff_equity_hurdle_rm_per_kwh:.4f}/kWh to meet "
        f"the {hurdle:.1f}% equity hurdle"
    )
if breakeven_parts:
    st.markdown("**Breakeven tariff:** " + "; ".join(breakeven_parts) + ".")

if metrics.project_irr_pct is None or metrics.equity_irr_pct is None:
    st.info(
        "IRR is shown as n/a when its cash-flow series changes sign more than "
        "once or has no real root."
    )

with st.expander("Preview annual cash flow (first 5 operating years)"):
    preview = [
        {
            "Year": row.year,
            "Energy (MWh)": round(row.energy_mwh),
            "Revenue (RM)": round(row.revenue_rm),
            "CFADS (RM)": round(row.cfads_rm),
            "Debt service (RM)": round(row.debt_service_rm),
            "DSCR": None if row.dscr is None else round(row.dscr, 2),
            "Project FCF (RM)": round(row.project_fcf_rm),
            "Equity FCF (RM)": round(row.equity_fcf_rm),
        }
        for row in result.rows[1:6]
    ]
    st.dataframe(preview, hide_index=True)
    st.caption("Amounts are rounded for display.")

st.divider()
st.caption(
    "Screening tool only — not investment, tax, legal or engineering advice. "
    "The model is pre-tax and not bankable."
)
