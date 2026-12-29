"""Streamlit app for the Malaysia Solar Investment Calculator.

Phase 2 app: all 22 parameters in the sidebar, scenario selector, summary,
annual cash flow, sensitivity tables and a method reference. Phase 3 added
Excel report export and Phase 5 adds assumption import from an Excel template.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from solar_calc import __version__
from solar_calc.assumptions import (
    AssumptionValidationError,
    Parameter,
    load_registry,
)
from solar_calc.engine import ModelResult, run_model
from solar_calc.excel_export import build_excel_report
from solar_calc.excel_import import (
    WorkbookImportError,
    build_input_template,
    diff_values,
    read_input_workbook,
)
from solar_calc.scenarios import SCENARIOS_BY_ID, apply_scenario, overlay_text
from solar_calc.sensitivity import (
    TornadoResult,
    TwoWayTable,
    tornado,
    two_way_table,
)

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
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
IMPORT_UPLOAD_VERSION_KEY = "import_uploader_version"

METRIC_SPECS: dict[str, dict[str, str]] = {
    "project_npv": {
        "label": "Project NPV",
        "axis": "Project NPV (RM)",
        "number_format": ",.0f",
        "axis_format": "~s",
    },
    "project_irr": {
        "label": "Project IRR",
        "axis": "Project IRR (%)",
        "number_format": ".2f",
        "axis_format": ".1f",
    },
    "equity_irr": {
        "label": "Equity IRR",
        "axis": "Equity IRR (%)",
        "number_format": ".2f",
        "axis_format": ".1f",
    },
}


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


def years(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f} years"


def compact_number(value: float) -> str:
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.4f}".rstrip("0").rstrip(".")


def metric_text(value: float | None, metric: str) -> str:
    if value is None:
        return "n/a"
    if metric == "project_npv":
        return money_millions(value)
    return f"{value:.2f}%"


def swing_text(value: float | None, metric: str) -> str:
    if value is None:
        return "n/a"
    if metric == "project_npv":
        return money_millions(value)
    return f"{value:.2f} pp"


def change_label(change: float) -> str:
    return "0%" if abs(change) < 1e-9 else f"{change:+g}%"


def cash_flow_frame(result: ModelResult) -> pd.DataFrame:
    rows = []
    for row in result.rows:
        rows.append(
            {
                "Year": row.year,
                "Energy (MWh)": round(row.energy_mwh),
                "Revenue (RM m)": round(row.revenue_rm / 1_000_000, 2),
                "OPEX (RM m)": round(row.opex_rm / 1_000_000, 2),
                "Replacement (RM m)": round(row.replacement_rm / 1_000_000, 2),
                "Reserve contribution (RM m)": round(
                    row.reserve_contribution_rm / 1_000_000, 2
                ),
                "CFADS (RM m)": round(row.cfads_rm / 1_000_000, 2),
                "Debt service (RM m)": round(row.debt_service_rm / 1_000_000, 2),
                "DSCR (x)": None if row.dscr is None else round(row.dscr, 2),
                "Project FCF (RM m)": round(row.project_fcf_rm / 1_000_000, 2),
                "Equity FCF (RM m)": round(row.equity_fcf_rm / 1_000_000, 2),
                "Debt closing (RM m)": round(row.debt_closing_rm / 1_000_000, 2),
                "Reserve closing (RM m)": round(row.reserve_closing_rm / 1_000_000, 2),
            }
        )
    return pd.DataFrame(rows)


def cumulative_cash_flow_chart(result: ModelResult) -> alt.Chart:
    rows = []
    project_cumulative = 0.0
    equity_cumulative = 0.0
    for row in result.rows:
        project_cumulative += row.project_fcf_rm
        equity_cumulative += row.equity_fcf_rm
        rows.append(
            {
                "year": row.year,
                "series": "Project",
                "cumulative_rm": project_cumulative,
            }
        )
        rows.append(
            {
                "year": row.year,
                "series": "Equity",
                "cumulative_rm": equity_cumulative,
            }
        )
    frame = pd.DataFrame(rows)
    return (
        alt.Chart(frame)
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title="Year", axis=alt.Axis(labelAngle=0)),
            y=alt.Y(
                "cumulative_rm:Q",
                title="Cumulative cash flow (RM)",
                axis=alt.Axis(format="~s"),
            ),
            color=alt.Color(
                "series:N",
                title=None,
                scale=alt.Scale(
                    domain=["Project", "Equity"],
                    range=["#1f77b4", "#d97706"],
                ),
                legend=alt.Legend(orient="top"),
            ),
            tooltip=[
                alt.Tooltip("year:O", title="Year"),
                alt.Tooltip("series:N", title="Series"),
                alt.Tooltip(
                    "cumulative_rm:Q",
                    title="Cumulative cash flow (RM)",
                    format=",.0f",
                ),
            ],
        )
        .properties(height=300)
    )


def dscr_chart(result: ModelResult, covenant: float) -> alt.Chart | None:
    rows = [
        {"year": row.year, "dscr": row.dscr}
        for row in result.rows
        if row.dscr is not None
    ]
    if not rows:
        return None
    frame = pd.DataFrame(rows)
    bars = (
        alt.Chart(frame)
        .mark_bar()
        .encode(
            x=alt.X("year:O", title="Year", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("dscr:Q", title="DSCR (x)"),
            tooltip=[
                alt.Tooltip("year:O", title="Year"),
                alt.Tooltip("dscr:Q", title="DSCR", format=".2f"),
            ],
        )
    )
    rule = (
        alt.Chart(pd.DataFrame({"covenant": [covenant]}))
        .mark_rule(color="#d62728", strokeDash=[4, 4])
        .encode(y=alt.Y("covenant:Q"))
    )
    return (bars + rule).properties(height=280)


def tornado_chart(
    result: TornadoResult, metric: str
) -> alt.Chart | None:
    spec = METRIC_SPECS[metric]
    rows = []
    for bar in result.bars:
        if bar.low_metric is None or bar.high_metric is None:
            continue
        rows.append(
            {
                "shock": bar.label,
                "low_case": bar.low_case,
                "high_case": bar.high_case,
                "low_outcome": bar.low_metric,
                "high_outcome": bar.high_metric,
                "min_value": min(bar.low_metric, bar.high_metric),
                "max_value": max(bar.low_metric, bar.high_metric),
                "swing": bar.swing if bar.swing is not None else 0.0,
            }
        )
    if not rows:
        return None
    frame = pd.DataFrame(rows)
    order = list(frame["shock"])
    chart = (
        alt.Chart(frame)
        .mark_bar(size=22)
        .encode(
            y=alt.Y("shock:N", title=None, sort=order),
            x=alt.X(
                "min_value:Q",
                title=spec["axis"],
                axis=alt.Axis(format=spec["axis_format"]),
            ),
            x2="max_value:Q",
            tooltip=[
                alt.Tooltip("shock:N", title="Shock"),
                alt.Tooltip("low_case:N", title="Low case"),
                alt.Tooltip(
                    "low_outcome:Q",
                    title="Low outcome",
                    format=spec["number_format"],
                ),
                alt.Tooltip("high_case:N", title="High case"),
                alt.Tooltip(
                    "high_outcome:Q",
                    title="High outcome",
                    format=spec["number_format"],
                ),
                alt.Tooltip(
                    "swing:Q",
                    title="Swing",
                    format=spec["number_format"],
                ),
            ],
        )
    )
    if result.base_metric is not None:
        rule = (
            alt.Chart(pd.DataFrame({"base": [result.base_metric]}))
            .mark_rule(color="#d62728", strokeDash=[4, 4])
            .encode(x=alt.X("base:Q"))
        )
        chart = chart + rule
    return chart.properties(height=260)


def tornado_frame(result: TornadoResult, metric: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Shock": bar.label,
                "Low case": bar.low_case,
                "Low outcome": metric_text(bar.low_metric, metric),
                "High case": bar.high_case,
                "High outcome": metric_text(bar.high_metric, metric),
                "Swing": swing_text(bar.swing, metric),
            }
            for bar in result.bars
        ]
    )


def two_way_frame(table: TwoWayTable) -> pd.DataFrame:
    row_labels = [change_label(change) for change in table.row_changes_pct]
    column_labels = [
        change_label(change) for change in table.column_changes_pct
    ]
    matrix = [
        [metric_text(value, table.metric) for value in row]
        for row in table.cells
    ]
    frame = pd.DataFrame(matrix, index=row_labels, columns=column_labels)
    frame.index.name = f"{table.row_label} \\ {table.column_label}"
    return frame


registry = load_registry()
parameter_groups: dict[str, list[Parameter]] = {}
for parameter in registry.parameters:
    parameter_groups.setdefault(parameter.category, []).append(parameter)


def reset_inputs() -> None:
    for parameter in registry.parameters:
        st.session_state.pop(parameter.id, None)
    st.session_state.pop("scenario", None)
    st.session_state.pop("sensitivity_metric", None)
    st.session_state.pop("import_flash", None)
    st.session_state.pop("pending_import", None)
    st.session_state[IMPORT_UPLOAD_VERSION_KEY] = (
        st.session_state.get(IMPORT_UPLOAD_VERSION_KEY, 0) + 1
    )


def apply_pending_import() -> None:
    pending = st.session_state.pop("pending_import", None)
    if not pending:
        return
    for parameter_id, value in pending["values"].items():
        st.session_state[parameter_id] = value
    st.session_state["scenario"] = "base"
    st.session_state[IMPORT_UPLOAD_VERSION_KEY] = (
        st.session_state.get(IMPORT_UPLOAD_VERSION_KEY, 0) + 1
    )
    st.session_state["import_flash"] = (
        f"Imported {pending['change_count']} changed parameter(s) from "
        f"{pending['filename']}. Scenario reset to Base."
    )


st.title("Malaysia Solar Investment Calculator")
st.caption(
    "Pre-feasibility screening for a grid-connected solar farm selling under "
    "a flat-tariff PPA in Malaysia."
)
st.info(
    f"Default assumptions are an illustrative 30 MWp example reviewed on "
    f"{registry.reviewed}. Benchmarks are sourced where available; items "
    "labelled as planning assumptions are not market data. This is a pre-tax "
    "screening tool, not a bankable model."
)
import_flash = st.session_state.pop("import_flash", None)
if import_flash:
    st.success(import_flash)

with st.sidebar:
    st.header("Assumptions")
    st.caption(
        "All 22 parameters from the model registry. Units and valid ranges are fixed."
    )
    base_values = dict(registry.defaults)
    for category, parameters in parameter_groups.items():
        with st.expander(category, expanded=category in OPEN_CATEGORIES):
            for parameter in parameters:
                base_values[parameter.id] = parameter_input(parameter)
    st.button("Reset to defaults", on_click=reset_inputs)

    upload_version = st.session_state.get(IMPORT_UPLOAD_VERSION_KEY, 0)
    with st.expander("Import assumptions from Excel", expanded=False):
        st.caption(
            "The template is filled with current base inputs, not scenario "
            "overlays. Importing replaces the base inputs and resets Scenario "
            "to Base."
        )
        try:
            template_bytes = build_input_template(base_values, registry)
        except AssumptionValidationError:
            template_bytes = None
            st.caption(
                "Fix sidebar validation errors before downloading a template, "
                "or upload an existing valid template."
            )
        if template_bytes is not None:
            st.download_button(
                "Download import template",
                data=template_bytes,
                file_name="solar-assumptions-template.xlsx",
                mime=XLSX_MIME,
                key="download_import_template",
            )

        uploaded = st.file_uploader(
            "Upload edited template (.xlsx)",
            type=["xlsx"],
            key=f"assumption_upload_{upload_version}",
        )
        if uploaded is None:
            st.session_state.pop("pending_import", None)
        else:
            try:
                imported_values = read_input_workbook(
                    uploaded.getvalue(), registry, filename=uploaded.name
                )
            except WorkbookImportError as exc:
                errors = list(exc.errors)
                shown = errors[:6]
                message = "Import failed:\n" + "\n".join(
                    f"- {error}" for error in shown
                )
                if len(errors) > len(shown):
                    message += f"\n- ... and {len(errors) - len(shown)} more."
                st.error(message)
            else:
                changes = diff_values(base_values, imported_values, registry)
                if not changes:
                    st.info("No differences from the current sidebar values.")
                else:
                    st.markdown(
                        f"**{len(changes)} parameter(s) differ from current base inputs.**"
                    )
                    preview = pd.DataFrame(
                        [
                            {
                                "Parameter": change.label,
                                "Current": (
                                    compact_number(change.current)
                                    if isinstance(change.current, (int, float))
                                    else "n/a"
                                ),
                                "Imported": compact_number(change.imported),
                                "Unit": change.unit,
                            }
                            for change in changes
                        ]
                    )
                    st.dataframe(preview, hide_index=True, width="stretch")
                    st.caption(
                        "Apply replaces the base sidebar inputs and resets "
                        "Scenario to Base. Only the Inputs sheet is read."
                    )
                    st.session_state["pending_import"] = {
                        "values": imported_values,
                        "filename": uploaded.name,
                        "change_count": len(changes),
                    }
                    st.button(
                        "Apply imported assumptions",
                        key="apply_import",
                        on_click=apply_pending_import,
                    )

scenario_id = st.radio(
    "Scenario",
    options=list(SCENARIOS_BY_ID),
    format_func=lambda key: SCENARIOS_BY_ID[key].label,
    horizontal=True,
    key="scenario",
)
scenario = SCENARIOS_BY_ID[scenario_id]
if scenario.overlays:
    st.caption(
        f"{scenario.description} Overlay: {overlay_text(scenario)}. "
        "Sidebar values are the base inputs; the scenario is applied on top."
    )
else:
    st.caption(
        "Inputs are used as entered. Choose Conservative or Optimistic to "
        "apply an overlay without changing the sidebar inputs."
    )

try:
    active_values = apply_scenario(base_values, scenario, registry)
    result = run_model(active_values, registry)
except AssumptionValidationError as exc:
    st.error("Input validation failed: " + "; ".join(exc.errors))
    st.stop()

metrics = result.metrics
capital = result.capital
active_tariff = active_values["ppa_tariff_rm_per_kwh"]
covenant = active_values["dscr_covenant_x"]
hurdle = active_values["equity_hurdle_rate_pct"]

export_metric = st.session_state.get("sensitivity_metric", "project_npv")
if export_metric not in METRIC_SPECS:
    export_metric = "project_npv"
excel_report = build_excel_report(base_values, registry, scenario, export_metric)
download_col, download_note_col = st.columns([1, 3])
with download_col:
    st.download_button(
        "Download Excel report",
        data=excel_report,
        file_name=f"malaysia-solar-investment-{scenario.id}-{export_metric}.xlsx",
        mime=XLSX_MIME,
        key="download_excel",
    )
with download_note_col:
    st.caption(
        "Excel snapshot for the active scenario and selected sensitivity "
        "metric. The workbook contains values, not formulas."
    )

summary_tab, cashflow_tab, sensitivity_tab, method_tab = st.tabs(
    ["Summary", "Cash flow", "Sensitivity", "Method & sources"]
)

with summary_tab:
    st.subheader("Headline metrics")
    st.caption(f"Scenario: {scenario.label}. All values are pre-tax and nominal.")

    first_row = st.columns(4)
    first_row[0].metric(
        "Total project cost", money_millions(capital.total_project_cost_rm)
    )
    first_row[1].metric(
        "First-year energy",
        f"{metrics.first_year_energy_mwh:,.0f} MWh",
    )
    first_row[2].metric("Project NPV", money_millions(metrics.project_npv_rm))
    first_row[3].metric("Project IRR", percentage(metrics.project_irr_pct))

    second_row = st.columns(4)
    second_row[0].metric("Equity IRR", percentage(metrics.equity_irr_pct))
    second_row[1].metric("LCOE", f"RM {metrics.lcoe_rm_per_kwh:.4f}/kWh")
    second_row[2].metric("Minimum DSCR", times(metrics.min_dscr))
    second_row[3].metric("Average DSCR", times(metrics.average_dscr))

    third_row = st.columns(3)
    third_row[0].metric("Equity multiple", times(metrics.equity_multiple))
    third_row[1].metric("Project payback", years(metrics.project_payback_years))
    third_row[2].metric("Equity payback", years(metrics.equity_payback_years))

    if metrics.min_dscr is not None and metrics.min_dscr < 1.0:
        st.error(
            f"Minimum DSCR of {metrics.min_dscr:.2f}x is below 1.0x: CFADS does "
            "not fully cover scheduled debt service. Shortfalls are funded by "
            "additional equity in those years."
        )
    elif metrics.min_dscr is not None and metrics.min_dscr < covenant:
        st.warning(
            f"Minimum DSCR of {metrics.min_dscr:.2f}x is below the "
            f"{covenant:.2f}x warning threshold. This is a warning only; any "
            "shortfall is funded by additional equity."
        )

    if metrics.project_irr_pct is None or metrics.equity_irr_pct is None:
        st.info(
            "IRR is shown as n/a when its cash-flow series changes sign more "
            "than once or has no real root. Payback is n/a when cumulative "
            "cash flow never becomes non-negative within the horizon."
        )

    st.subheader("Tariff check")
    breakeven_npv = metrics.breakeven_tariff_npv_rm_per_kwh
    breakeven_equity = metrics.breakeven_tariff_equity_hurdle_rm_per_kwh
    tariff_row = st.columns(3)
    tariff_row[0].metric("Active flat PPA tariff", f"RM {active_tariff:.4f}/kWh")
    tariff_row[1].metric(
        "Breakeven: project NPV = 0",
        "n/a" if breakeven_npv is None else f"RM {breakeven_npv:.4f}/kWh",
    )
    tariff_row[2].metric(
        f"Breakeven: equity IRR = {hurdle:.1f}%",
        "n/a" if breakeven_equity is None else f"RM {breakeven_equity:.4f}/kWh",
    )
    if breakeven_npv is not None:
        gap = active_tariff - breakeven_npv
        if abs(gap) < 1e-9:
            position = "equal to"
        elif gap > 0:
            position = f"above by RM {gap:.4f}/kWh"
        else:
            position = f"below by RM {abs(gap):.4f}/kWh"
        st.caption(
            f"The active flat tariff is {position} the project-NPV breakeven tariff."
        )

with cashflow_tab:
    st.subheader("Cumulative cash flow")
    st.altair_chart(cumulative_cash_flow_chart(result), width="stretch")
    st.caption(
        "Year 0 includes total project cost for the project series and the "
        "equity contribution for the equity series."
    )

    st.subheader("Debt service coverage")
    chart = dscr_chart(result, covenant)
    if chart is None:
        st.info(
            "No debt is modelled in this scenario, so DSCR is not applicable."
        )
    else:
        st.altair_chart(chart, width="stretch")
        st.caption(
            f"Dashed line: DSCR warning threshold of {covenant:.2f}x. "
            "DSCR is measured after maintenance-reserve contributions."
        )

    st.subheader("Annual cash flow")
    st.dataframe(cash_flow_frame(result), hide_index=True, width="stretch")
    st.caption(
        "Amounts in RM million, rounded for display. Year 0 is construction; "
        "Years 1 to N are operating years."
    )

with sensitivity_tab:
    st.caption(
        "Sensitivity is calculated around the active scenario: "
        f"{scenario.label}. Low and high cases are shown for each shock."
    )
    metric = st.selectbox(
        "Metric",
        options=list(METRIC_SPECS),
        format_func=lambda key: METRIC_SPECS[key]["label"],
        key="sensitivity_metric",
    )
    tornado_result = tornado(active_values, metric=metric, registry=registry)

    st.subheader("One-way sensitivity")
    chart = tornado_chart(tornado_result, metric)
    if chart is None:
        st.info("Tornado chart is not available for this metric.")
    else:
        st.altair_chart(chart, width="stretch")
        st.caption(
            "Dashed line marks the active-case value. Bars are ordered by swing."
        )
    st.dataframe(tornado_frame(tornado_result, metric), hide_index=True, width="stretch")

    st.subheader("Two-way sensitivity")
    for row_shock_id, column_shock_id in (
        ("tariff", "capex"),
        ("tariff", "yield"),
    ):
        table = two_way_table(
            active_values,
            row_shock_id,
            column_shock_id,
            metric=metric,
            registry=registry,
        )
        st.markdown(f"**{table.row_label} × {table.column_label}**")
        st.dataframe(two_way_frame(table), width="stretch")
        st.caption(
            f"Rows: {table.row_label.lower()} change; columns: "
            f"{table.column_label} change, relative to the active scenario "
            "(0%). n/a means the metric is not available for that cell."
        )

with method_tab:
    st.subheader("Active assumptions")
    st.caption(
        f"Registry schema {registry.schema_version}; status {registry.status}; "
        f"last reviewed {registry.reviewed}. Active values include the selected "
        "scenario overlay. Planning assumptions are labelled in the Source "
        "column; full references are in docs/sources.md."
    )
    assumption_rows = [
        {
            "Category": parameter.category,
            "Parameter": parameter.label,
            "Unit": parameter.unit,
            "Base": compact_number(base_values[parameter.id]),
            "Active": compact_number(active_values[parameter.id]),
            "Source": parameter.source,
            "Source URL": parameter.source_url,
            "Note": parameter.note,
        }
        for parameter in registry.parameters
    ]
    st.dataframe(pd.DataFrame(assumption_rows), hide_index=True, width="stretch")

    st.subheader("Method summary")
    st.markdown(
        """
- **Energy:** capacity × first-year specific yield × (1 − degradation)^(year − 1).
- **Revenue:** energy × flat PPA tariff. There is no tariff escalation or merchant revenue.
- **Capital cost:** EPC, grid connection and development cost per Wp, plus contingency, financing fees and IDC.
- **OPEX:** fixed O&M, land/admin and insurance, escalated annually, plus a maintenance reserve that pre-funds scheduled replacements.
- **Financing:** fixed-rate annuity debt; DSCR is CFADS after the reserve contribution divided by debt service.
- **Returns:** project NPV, project IRR, equity IRR, LCOE, equity multiple, payback and breakeven tariffs. IRR and payback are shown as n/a when not meaningful.
"""
    )
    st.caption(
        "Full formulas, timing conventions and governance are in "
        "docs/methodology.md in the repository."
    )

    st.subheader("Excluded from this model")
    st.markdown(
        """
- Tax, capital allowances and incentives; all returns are pre-tax.
- Post-PPA revenue, residual value, decommissioning and merchant sales.
- Construction-period cash-flow timing; all capital is spent at year 0 and financing fees/IDC are an estimate.
- Debt service reserves, default mechanics, refinancing and cash sweeps.
- Working capital, tariff escalation, foreign exchange, carbon/REC revenue.
- Hourly/GIS energy simulation, weather uncertainty, P50/P90 and Monte Carlo.
"""
    )
    st.caption(
        "Screening tool only — not investment, tax, legal or engineering advice."
    )

st.divider()
st.caption(
    f"Malaysia Solar Investment Calculator v{__version__} — pre-tax screening model. "
    "Not investment, tax, legal or engineering advice and not a bankable financial model."
)
