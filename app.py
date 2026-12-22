"""Streamlit app for the Malaysia Solar Investment Calculator.

Phase 2 is in progress. The sidebar exposes all 22 parameters; the main area
still shows a compact summary rather than the full tabbed interface.
"""

from __future__ import annotations

import streamlit as st

from solar_calc.assumptions import (
    AssumptionValidationError,
    Parameter,
    Registry,
    load_registry,
)
from solar_calc.engine import run_model

st.set_page_config(
    page_title="Malaysia Solar Investment Calculator",
    page_icon="☀️",
    layout="wide",
)

INPUT_SETTINGS: dict[str, tuple[float | int, str]] = {
    "capacity_mwp": (0.5, "%.1f"),
    "ppa_term_years": (1, "%d"),
    "specific_yield_kwh_per_kwp_year": (10.0, "%.0f"),
    "degradation_rate_pct_per_year": (0.1, "%.1f"),
    "ppa_tariff_rm_per_kwh": (0.01, "%.2f"),
    "epc_cost_rm_per_wp": (0.05, "%.2f"),
    "grid_connection_cost_rm_per_wp": (0.05, "%.2f"),
    "development_cost_rm_per_wp": (0.05, "%.2f"),
    "contingency_pct": (0.5, "%.1f"),
    "financing_cost_pct": (0.5, "%.1f"),
    "om_cost_rm_per_mwp_year": (1_000.0, "%.0f"),
    "land_and_admin_cost_rm_per_mwp_year": (1_000.0, "%.0f"),
    "insurance_pct_of_project_cost_per_year": (0.05, "%.2f"),
    "opex_inflation_pct_per_year": (0.1, "%.1f"),
    "replacement_cost_rm_per_mwp": (5_000.0, "%.0f"),
    "replacement_interval_years": (1, "%d"),
    "gearing_pct": (0.5, "%.1f"),
    "interest_rate_pct_per_year": (0.25, "%.2f"),
    "debt_tenor_years": (1, "%d"),
    "dscr_covenant_x": (0.05, "%.2f"),
    "discount_rate_pct": (0.25, "%.2f"),
    "equity_hurdle_rate_pct": (0.25, "%.2f"),
}

OPEN_CATEGORIES = {"Plant", "Energy", "Revenue"}


def parameter_input(parameter: Parameter) -> float | int:
    step, number_format = INPUT_SETTINGS[parameter.id]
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
parameter_groups: dict[str, list[Parameter]] = {}
for parameter in registry.parameters:
    parameter_groups.setdefault(parameter.category, []).append(parameter)


def reset_sidebar_inputs() -> None:
    for parameter in registry.parameters:
        st.session_state.pop(parameter.id, None)


st.title("Malaysia Solar Investment Calculator")
st.caption(
    "Pre-feasibility screening for a grid-connected solar farm selling under "
    "a flat-tariff PPA in Malaysia."
)
st.warning(
    "Phase 2 is in progress: the full 22-parameter sidebar is wired, but the "
    "tabbed results, charts and sensitivity UI are not built yet. Defaults are "
    "provisional synthetic values, not Malaysian market benchmarks."
)

with st.sidebar:
    st.header("Assumptions")
    st.caption("All 22 parameters from the model registry. Units and valid ranges are fixed.")
    values = dict(registry.defaults)
    for category, parameters in parameter_groups.items():
        with st.expander(category, expanded=category in OPEN_CATEGORIES):
            for parameter in parameters:
                values[parameter.id] = parameter_input(parameter)
    st.button("Reset to defaults", on_click=reset_sidebar_inputs)

try:
    result = run_model(values, registry)
except AssumptionValidationError as exc:
    st.error("Input validation failed: " + "; ".join(exc.errors))
    st.stop()

metrics = result.metrics
capital = result.capital

first_row = st.columns(3)
first_row[0].metric(
    "Total project cost", money_millions(capital.total_project_cost_rm)
)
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
