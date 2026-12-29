"""Excel report export for the Malaysia Solar Investment Calculator.

The workbook is a snapshot of values computed by the Python engine. It is not
an interactive Excel model and contains no formulas.
"""

from __future__ import annotations

from collections.abc import Mapping
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from solar_calc.assumptions import Registry, validate_values
from solar_calc.engine import ModelResult, run_model
from solar_calc.scenarios import Scenario, apply_scenario, overlay_text
from solar_calc.sensitivity import (
    TornadoResult,
    TwoWayTable,
    tornado,
    two_way_table,
)

REPORT_FORMAT_VERSION = "2026-12-29b"

DISCLAIMER = (
    "Screening tool only. Not investment, tax, legal or engineering advice "
    "and not a bankable financial model."
)

METRIC_LABELS = {
    "project_npv": "Project NPV",
    "project_irr": "Project IRR",
    "equity_irr": "Equity IRR",
}

_MONEY_FMT = "#,##0;[Red](#,##0)"
_PCT2_FMT = '0.00"%"'
_PCT_SWING_FMT = '0.00" pp"'
_X2_FMT = '0.00"x"'
_YEARS_FMT = '0.0" years"'
_TARIFF_FMT = "0.0000"
_INT_FMT = "#,##0"

_TITLE_FONT = Font(bold=True, size=14, color="1F4E78")
_SECTION_FONT = Font(bold=True, size=11, color="1F4E78")
_NOTE_FONT = Font(italic=True, size=9, color="595959")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_LINK_FONT = Font(color="0563C1", underline="single")
_WRAP_TOP = Alignment(wrap_text=True, vertical="top")
_NO_WRAP = Alignment(wrap_text=False)
_CENTER = Alignment(horizontal="center", vertical="center")


def _na(value: float | None) -> float | str:
    return "n/a" if value is None else value


def _write_value(
    ws: Worksheet,
    row: int,
    column: int,
    value: float | None,
    number_format: str | None = None,
) -> None:
    cell = ws.cell(row=row, column=column, value=_na(value))
    if value is not None and number_format:
        cell.number_format = number_format


def _write_header(ws: Worksheet, row: int, headers: list[str]) -> None:
    for column, header in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=column, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER


def _set_widths(ws: Worksheet, widths: dict[str, float]) -> None:
    for column, width in widths.items():
        ws.column_dimensions[column].width = width


def _section(ws: Worksheet, row: int, title: str) -> None:
    cell = ws.cell(row=row, column=1, value=title)
    cell.font = _SECTION_FONT


def _metric_format(metric: str) -> str:
    return _MONEY_FMT if metric == "project_npv" else _PCT2_FMT


def _pct_label(change: float) -> str:
    return "0%" if abs(change) < 1e-9 else f"{change:+g}%"


def _metric_headers(metric: str) -> tuple[str, str, str]:
    if metric == "project_npv":
        return "Low outcome (RM)", "High outcome (RM)", "Swing (RM)"
    return "Low outcome (%)", "High outcome (%)", "Swing (pp)"


def _write_summary(
    ws: Worksheet,
    result: ModelResult,
    registry: Registry,
    scenario: Scenario,
    metric: str,
) -> None:
    metrics = result.metrics
    capital = result.capital

    ws["A1"] = "Malaysia Solar Investment Calculator"
    ws["A1"].font = _TITLE_FONT
    ws["A2"] = (
        "Pre-tax screening report - snapshot values from the Python engine. "
        + DISCLAIMER
    )
    ws["A2"].font = _NOTE_FONT
    ws["A2"].alignment = _NO_WRAP
    ws["D4"] = f"Report format {REPORT_FORMAT_VERSION}"
    ws["D4"].font = _NOTE_FONT

    meta = [
        ("Scenario", scenario.label),
        ("Scenario overlay", overlay_text(scenario)),
        ("Registry status", f"{registry.status}; last reviewed {registry.reviewed}"),
        ("Sensitivity metric", METRIC_LABELS[metric]),
        ("Currency", "Malaysian ringgit (RM)"),
    ]
    row = 4
    for label, value in meta:
        ws.cell(row=row, column=1, value=label)
        cell = ws.cell(row=row, column=2, value=value)
        cell.alignment = _WRAP_TOP
        row += 1
    ws["B5"].alignment = _NO_WRAP
    ws["B6"].alignment = _NO_WRAP

    row += 1
    _section(ws, row, "Key metrics")
    row += 1
    _write_header(ws, row, ["Metric", "Value", "Unit"])
    row += 1
    metric_rows = [
        ("Total project cost", capital.total_project_cost_rm, _MONEY_FMT, "RM"),
        ("First-year energy", metrics.first_year_energy_mwh, _INT_FMT, "MWh"),
        ("Capacity factor", metrics.capacity_factor_pct, _PCT2_FMT, "%"),
        ("Project NPV", metrics.project_npv_rm, _MONEY_FMT, "RM"),
        ("Project IRR", metrics.project_irr_pct, _PCT2_FMT, "%"),
        ("Equity IRR", metrics.equity_irr_pct, _PCT2_FMT, "%"),
        ("LCOE", metrics.lcoe_rm_per_kwh, _TARIFF_FMT, "RM/kWh"),
        ("Equity multiple", metrics.equity_multiple, _X2_FMT, "x"),
        ("Project payback", metrics.project_payback_years, _YEARS_FMT, "years"),
        ("Equity payback", metrics.equity_payback_years, _YEARS_FMT, "years"),
        ("Minimum DSCR", metrics.min_dscr, _X2_FMT, "x"),
        ("Average DSCR", metrics.average_dscr, _X2_FMT, "x"),
        (
            "Breakeven tariff - project NPV = 0",
            metrics.breakeven_tariff_npv_rm_per_kwh,
            _TARIFF_FMT,
            "RM/kWh",
        ),
        (
            "Breakeven tariff - equity hurdle rate",
            metrics.breakeven_tariff_equity_hurdle_rm_per_kwh,
            _TARIFF_FMT,
            "RM/kWh",
        ),
    ]
    for label, value, number_format, unit in metric_rows:
        ws.cell(row=row, column=1, value=label)
        _write_value(ws, row, 2, value, number_format)
        ws.cell(row=row, column=3, value=unit)
        row += 1

    row += 1
    _section(ws, row, "Capital structure")
    row += 1
    _write_header(ws, row, ["Item", "Value (RM)"])
    row += 1
    capital_rows = [
        ("EPC cost", capital.epc_cost_rm),
        ("Grid connection cost", capital.grid_connection_cost_rm),
        ("Development and owner's costs", capital.development_cost_rm),
        ("Base capex", capital.base_capex_rm),
        ("Contingency", capital.contingency_rm),
        ("Capex before financing", capital.capex_before_financing_rm),
        ("Financing fees and IDC", capital.financing_cost_rm),
        ("Total project cost", capital.total_project_cost_rm),
        ("Debt", capital.debt_rm),
        ("Equity", capital.equity_rm),
        ("Annual debt service", capital.annual_debt_service_rm),
    ]
    for label, value in capital_rows:
        ws.cell(row=row, column=1, value=label)
        _write_value(ws, row, 2, value, _MONEY_FMT)
        row += 1

    row += 1
    _section(ws, row, "Notes")
    row += 1
    notes = [
        "All values are snapshots from the Python engine; the workbook contains no formulas.",
        "Values in the Assumptions sheet are the inputs used for this report. Base is the sidebar input; Active includes the scenario overlay.",
        "Default assumptions were reviewed on "
        + registry.reviewed
        + ". Some values are author planning assumptions, not market data. See docs/sources.md.",
        "Methodology, timing conventions and exclusions are in docs/methodology.md.",
    ]
    for note in notes:
        cell = ws.cell(row=row, column=1, value=note)
        cell.alignment = _NO_WRAP
        row += 1

    _set_widths(ws, {"A": 44, "B": 30, "C": 12})


def _write_assumptions(
    ws: Worksheet,
    result: ModelResult,
    base_values: Mapping[str, Any],
    registry: Registry,
) -> None:
    active_values = result.inputs
    ws["A1"] = "Assumptions"
    ws["A1"].font = _TITLE_FONT
    ws["A2"] = (
        "Base = sidebar inputs; Active = inputs after the scenario overlay. "
        "Values are in the unit shown. Source metadata is recorded for every parameter."
    )
    ws["A2"].font = _NOTE_FONT
    ws["A2"].alignment = _NO_WRAP

    headers = [
        "Category",
        "Parameter ID",
        "Parameter",
        "Unit",
        "Base",
        "Active",
        "Source",
        "Source URL",
        "Note",
    ]
    header_row = 4
    _write_header(ws, header_row, headers)
    row = header_row + 1
    for parameter in registry.parameters:
        ws.cell(row=row, column=1, value=parameter.category)
        ws.cell(row=row, column=2, value=parameter.id)
        ws.cell(row=row, column=3, value=parameter.label)
        ws.cell(row=row, column=4, value=parameter.unit)
        ws.cell(row=row, column=5, value=base_values[parameter.id])
        ws.cell(row=row, column=6, value=active_values[parameter.id])
        ws.cell(row=row, column=7, value=parameter.source).alignment = _WRAP_TOP
        url_cell = ws.cell(row=row, column=8, value=parameter.source_url or None)
        url_cell.alignment = _WRAP_TOP
        if parameter.source_url:
            url_cell.hyperlink = parameter.source_url
            url_cell.font = _LINK_FONT
        ws.cell(row=row, column=9, value=parameter.note).alignment = _WRAP_TOP
        ws.row_dimensions[row].height = 48
        row += 1

    ws.freeze_panes = f"A{header_row + 1}"
    _set_widths(
        ws,
        {
            "A": 11,
            "B": 38,
            "C": 40,
            "D": 28,
            "E": 13,
            "F": 13,
            "G": 68,
            "H": 52,
            "I": 62,
        },
    )


def _write_cash_flow(ws: Worksheet, result: ModelResult) -> None:
    ws["A1"] = "Annual cash flow"
    ws["A1"].font = _TITLE_FONT
    ws["A2"] = (
        "Year 0 is construction; Years 1 to N are operating years. Amounts are in RM."
    )
    ws["A2"].font = _NOTE_FONT

    headers = [
        "Year",
        "Energy (MWh)",
        "Revenue (RM)",
        "OPEX (RM)",
        "Replacement capex (RM)",
        "Reserve contribution (RM)",
        "Reserve closing (RM)",
        "CFADS (RM)",
        "Debt service (RM)",
        "DSCR (x)",
        "Project FCF (RM)",
        "Equity FCF (RM)",
        "Cumulative project FCF (RM)",
        "Cumulative equity FCF (RM)",
    ]
    header_row = 4
    _write_header(ws, header_row, headers)
    row_number = header_row + 1
    project_cumulative = 0.0
    equity_cumulative = 0.0
    for row in result.rows:
        project_cumulative += row.project_fcf_rm
        equity_cumulative += row.equity_fcf_rm
        values: list[tuple[float | int | None, str | None]] = [
            (row.year, None),
            (row.energy_mwh, _INT_FMT),
            (row.revenue_rm, _MONEY_FMT),
            (row.opex_rm, _MONEY_FMT),
            (row.replacement_rm, _MONEY_FMT),
            (row.reserve_contribution_rm, _MONEY_FMT),
            (row.reserve_closing_rm, _MONEY_FMT),
            (row.cfads_rm, _MONEY_FMT),
            (row.debt_service_rm, _MONEY_FMT),
            (row.dscr, _X2_FMT),
            (row.project_fcf_rm, _MONEY_FMT),
            (row.equity_fcf_rm, _MONEY_FMT),
            (project_cumulative, _MONEY_FMT),
            (equity_cumulative, _MONEY_FMT),
        ]
        for column, (value, number_format) in enumerate(values, start=1):
            _write_value(ws, row_number, column, value, number_format)
        row_number += 1

    ws.freeze_panes = f"A{header_row + 1}"
    widths = {"A": 8}
    for column in "BCDEFGHIJKLMN":
        widths[column] = 18
    _set_widths(ws, widths)


def _write_debt_schedule(ws: Worksheet, result: ModelResult) -> None:
    ws["A1"] = "Debt schedule"
    ws["A1"].font = _TITLE_FONT
    ws["A2"] = (
        "DSCR is CFADS after maintenance-reserve contributions divided by debt service."
    )
    ws["A2"].font = _NOTE_FONT
    ws["A4"] = "DSCR warning threshold"
    _write_value(
        ws, 4, 2, result.inputs["dscr_covenant_x"], _X2_FMT
    )

    headers = [
        "Year",
        "Opening debt (RM)",
        "Interest (RM)",
        "Principal (RM)",
        "Debt service (RM)",
        "Closing debt (RM)",
        "CFADS (RM)",
        "DSCR (x)",
    ]
    header_row = 6
    if result.capital.debt_rm <= 0.0:
        ws.cell(row=header_row, column=1, value="No debt is modelled in this scenario.")
    else:
        _write_header(ws, header_row, headers)
        row_number = header_row + 1
        for row in result.rows:
            if row.debt_service_rm <= 0.0:
                continue
            values: list[tuple[float | int | None, str | None]] = [
                (row.year, None),
                (row.debt_opening_rm, _MONEY_FMT),
                (row.interest_rm, _MONEY_FMT),
                (row.principal_rm, _MONEY_FMT),
                (row.debt_service_rm, _MONEY_FMT),
                (row.debt_closing_rm, _MONEY_FMT),
                (row.cfads_rm, _MONEY_FMT),
                (row.dscr, _X2_FMT),
            ]
            for column, (value, number_format) in enumerate(values, start=1):
                _write_value(ws, row_number, column, value, number_format)
            row_number += 1
        ws.freeze_panes = f"A{header_row + 1}"

    _set_widths(
        ws,
        {
            "A": 10,
            "B": 20,
            "C": 18,
            "D": 18,
            "E": 20,
            "F": 20,
            "G": 20,
            "H": 12,
        },
    )


def _write_two_way(
    ws: Worksheet,
    start_row: int,
    table: TwoWayTable,
) -> int:
    row = start_row
    ws.cell(row=row, column=1, value=f"{table.row_label} x {table.column_label}").font = (
        _SECTION_FONT
    )
    row += 1
    _write_header(
        ws,
        row,
        [f"{table.row_label} \\ {table.column_label}"]
        + [_pct_label(change) for change in table.column_changes_pct],
    )
    row += 1
    number_format = _metric_format(table.metric)
    for row_change, row_values in zip(
        table.row_changes_pct, table.cells, strict=True
    ):
        ws.cell(row=row, column=1, value=_pct_label(row_change))
        for column, value in enumerate(row_values, start=2):
            _write_value(ws, row, column, value, number_format)
        row += 1
    return row


def _write_sensitivity(
    ws: Worksheet,
    tornado_result: TornadoResult,
    capex_table: TwoWayTable,
    yield_table: TwoWayTable,
    metric: str,
) -> None:
    ws["A1"] = "Sensitivity"
    ws["A1"].font = _TITLE_FONT
    ws["A2"] = (
        "Calculated around the active scenario. Values are snapshots from the "
        "Python engine; n/a means the metric is unavailable."
    )
    ws["A2"].font = _NOTE_FONT
    ws["A4"] = "Metric"
    ws["B4"] = METRIC_LABELS[metric]
    ws["A5"] = "Active-case value"
    _write_value(ws, 5, 2, tornado_result.base_metric, _metric_format(metric))

    row = 7
    _section(ws, row, "One-way sensitivity")
    row += 1
    low_header, high_header, swing_header = _metric_headers(metric)
    _write_header(
        ws,
        row,
        ["Shock", "Low case", low_header, "High case", high_header, swing_header],
    )
    row += 1
    outcome_format = _metric_format(metric)
    swing_format = _MONEY_FMT if metric == "project_npv" else _PCT_SWING_FMT
    for bar in tornado_result.bars:
        ws.cell(row=row, column=1, value=bar.label)
        ws.cell(row=row, column=2, value=bar.low_case)
        _write_value(ws, row, 3, bar.low_metric, outcome_format)
        ws.cell(row=row, column=4, value=bar.high_case)
        _write_value(ws, row, 5, bar.high_metric, outcome_format)
        _write_value(ws, row, 6, bar.swing, swing_format)
        row += 1

    row += 1
    _section(ws, row, "Two-way sensitivity")
    row += 2
    row = _write_two_way(ws, row, capex_table)
    row += 2
    _write_two_way(ws, row, yield_table)

    for column in "ABCDEF":
        ws.column_dimensions[column].width = 20
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 24


def build_excel_report(
    base_values: Mapping[str, Any],
    registry: Registry,
    scenario: Scenario,
    metric: str = "project_npv",
) -> bytes:
    """Build a five-sheet Excel report and return the .xlsx bytes."""
    if metric not in METRIC_LABELS:
        options = ", ".join(METRIC_LABELS)
        raise ValueError(f"unsupported metric {metric!r}; choose one of: {options}")

    base = validate_values(base_values, registry)
    active = apply_scenario(base, scenario, registry)
    result = run_model(active, registry)

    tornado_result = tornado(active, metric=metric, registry=registry)
    capex_table = two_way_table(
        active, "tariff", "capex", metric=metric, registry=registry
    )
    yield_table = two_way_table(
        active, "tariff", "yield", metric=metric, registry=registry
    )

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    assumptions = workbook.create_sheet("Assumptions")
    cash_flow = workbook.create_sheet("Cash Flow")
    debt_schedule = workbook.create_sheet("Debt Schedule")
    sensitivity = workbook.create_sheet("Sensitivity")

    _write_summary(summary, result, registry, scenario, metric)
    _write_assumptions(assumptions, result, base, registry)
    _write_cash_flow(cash_flow, result)
    _write_debt_schedule(debt_schedule, result)
    _write_sensitivity(
        sensitivity, tornado_result, capex_table, yield_table, metric
    )

    workbook.properties.title = "Malaysia Solar Investment Calculator - Report"
    workbook.properties.creator = "Malaysia Solar Investment Calculator"
    workbook.properties.description = DISCLAIMER

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
