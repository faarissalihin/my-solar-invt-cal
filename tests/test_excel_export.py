from __future__ import annotations

from io import BytesIO

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from solar_calc.assumptions import Registry, load_registry
from solar_calc.engine import run_model
from solar_calc.excel_export import REPORT_FORMAT_VERSION, build_excel_report
from solar_calc.scenarios import (
    SCENARIOS_BY_ID,
    apply_scenario,
    overlay_text,
)
from solar_calc.sensitivity import tornado, two_way_table


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry()


def load_report(data: bytes):
    return load_workbook(BytesIO(data), data_only=True)


def find_label(ws: Worksheet, label: str, column: int = 1) -> int:
    for row in range(1, ws.max_row + 1):
        if ws.cell(row=row, column=column).value == label:
            return row
    raise AssertionError(f"label {label!r} not found in {ws.title}")


def header_columns(ws: Worksheet, header_row: int) -> dict[str, int]:
    return {
        ws.cell(row=header_row, column=column).value: column
        for column in range(1, ws.max_column + 1)
        if ws.cell(row=header_row, column=column).value is not None
    }


def pct_label(change: float) -> str:
    return "0%" if abs(change) < 1e-9 else f"{change:+g}%"


def test_workbook_structure_summary_and_cash_flow(registry: Registry) -> None:
    base = dict(registry.defaults)
    scenario = SCENARIOS_BY_ID["base"]
    data = build_excel_report(base, registry, scenario)
    workbook = load_report(data)
    result = run_model(base, registry)

    assert data.startswith(b"PK")
    assert workbook.sheetnames == [
        "Summary",
        "Assumptions",
        "Cash Flow",
        "Debt Schedule",
        "Sensitivity",
    ]

    summary = workbook["Summary"]
    assert summary["A1"].value == "Malaysia Solar Investment Calculator"
    assert summary["D4"].value == f"Report format {REPORT_FORMAT_VERSION}"
    assert summary.cell(row=find_label(summary, "Scenario"), column=2).value == "Base"
    assert (
        summary.cell(row=find_label(summary, "Scenario overlay"), column=2).value
        == overlay_text(scenario)
    )
    registry_status = summary.cell(
        row=find_label(summary, "Registry status"), column=2
    ).value
    assert registry.status in registry_status
    assert registry.reviewed in registry_status
    assert summary.cell(row=find_label(summary, "Sensitivity metric"), column=2).value == "Project NPV"

    expected_metrics = {
        "Total project cost": result.capital.total_project_cost_rm,
        "First-year energy": result.metrics.first_year_energy_mwh,
        "Capacity factor": result.metrics.capacity_factor_pct,
        "Project NPV": result.metrics.project_npv_rm,
        "Project IRR": result.metrics.project_irr_pct,
        "Equity IRR": result.metrics.equity_irr_pct,
        "LCOE": result.metrics.lcoe_rm_per_kwh,
        "Equity multiple": result.metrics.equity_multiple,
        "Project payback": result.metrics.project_payback_years,
        "Equity payback": result.metrics.equity_payback_years,
        "Minimum DSCR": result.metrics.min_dscr,
        "Average DSCR": result.metrics.average_dscr,
        "Breakeven tariff - project NPV = 0": (
            result.metrics.breakeven_tariff_npv_rm_per_kwh
        ),
        "Breakeven tariff - equity hurdle rate": (
            result.metrics.breakeven_tariff_equity_hurdle_rm_per_kwh
        ),
    }
    for label, expected in expected_metrics.items():
        cell = summary.cell(row=find_label(summary, label), column=2)
        assert cell.value == pytest.approx(expected)

    total_project_cost_row = find_label(summary, "Total project cost")
    assert summary.cell(row=total_project_cost_row, column=2).number_format == (
        "#,##0;[Red](#,##0)"
    )
    assert summary.cell(row=find_label(summary, "Project IRR"), column=2).number_format == (
        '0.00"%"'
    )
    assert summary.cell(row=find_label(summary, "Debt"), column=2).value == pytest.approx(
        result.capital.debt_rm
    )
    assert summary.cell(row=find_label(summary, "Equity"), column=2).value == pytest.approx(
        result.capital.equity_rm
    )

    cash_flow = workbook["Cash Flow"]
    columns = header_columns(cash_flow, 4)
    first_row = 5
    assert cash_flow.cell(row=first_row, column=columns["Year"]).value == 0
    project_cumulative = 0.0
    equity_cumulative = 0.0
    for index, expected in enumerate(result.rows):
        row = first_row + index
        project_cumulative += expected.project_fcf_rm
        equity_cumulative += expected.equity_fcf_rm
        assert cash_flow.cell(row=row, column=columns["Year"]).value == expected.year
        assert cash_flow.cell(row=row, column=columns["Energy (MWh)"]).value == pytest.approx(
            expected.energy_mwh
        )
        assert cash_flow.cell(row=row, column=columns["Revenue (RM)"]).value == pytest.approx(
            expected.revenue_rm
        )
        assert cash_flow.cell(row=row, column=columns["CFADS (RM)"]).value == pytest.approx(
            expected.cfads_rm
        )
        assert cash_flow.cell(
            row=row, column=columns["Project FCF (RM)"]
        ).value == pytest.approx(expected.project_fcf_rm)
        assert cash_flow.cell(
            row=row, column=columns["Equity FCF (RM)"]
        ).value == pytest.approx(expected.equity_fcf_rm)
        assert cash_flow.cell(
            row=row, column=columns["Cumulative project FCF (RM)"]
        ).value == pytest.approx(project_cumulative)
        assert cash_flow.cell(
            row=row, column=columns["Cumulative equity FCF (RM)"]
        ).value == pytest.approx(equity_cumulative)
        dscr_value = cash_flow.cell(row=row, column=columns["DSCR (x)"]).value
        if expected.dscr is None:
            assert dscr_value == "n/a"
        else:
            assert dscr_value == pytest.approx(expected.dscr)
    assert cash_flow.max_row == 4 + len(result.rows)


def test_assumptions_sheet_records_sources_and_defaults(registry: Registry) -> None:
    base = dict(registry.defaults)
    workbook = load_report(
        build_excel_report(base, registry, SCENARIOS_BY_ID["base"])
    )
    assumptions = workbook["Assumptions"]
    columns = header_columns(assumptions, 4)
    assert columns["Parameter ID"] == 2
    assert columns["Base"] == 5
    assert columns["Active"] == 6
    assert columns["Source"] == 7
    assert columns["Source URL"] == 8

    header_row = 4
    data_rows = assumptions.max_row - header_row
    assert data_rows == len(registry.parameters) == 22
    for offset, parameter in enumerate(registry.parameters, start=1):
        row = header_row + offset
        assert assumptions.cell(row=row, column=2).value == parameter.id
        assert assumptions.cell(row=row, column=3).value == parameter.label
        assert assumptions.cell(row=row, column=4).value == parameter.unit
        assert assumptions.cell(row=row, column=5).value == pytest.approx(
            parameter.default
        )
        assert assumptions.cell(row=row, column=6).value == pytest.approx(
            parameter.default
        )
        assert assumptions.cell(row=row, column=7).value == parameter.source
        assert assumptions.cell(row=row, column=8).value == (
            parameter.source_url or None
        )


def test_debt_schedule_reconciles_with_engine(registry: Registry) -> None:
    base = dict(registry.defaults)
    result = run_model(base, registry)
    workbook = load_report(
        build_excel_report(base, registry, SCENARIOS_BY_ID["base"])
    )
    debt = workbook["Debt Schedule"]
    columns = header_columns(debt, 6)
    assert debt.cell(row=4, column=2).value == pytest.approx(
        base["dscr_covenant_x"]
    )

    debt_rows = [row for row in result.rows if row.debt_service_rm > 0.0]
    assert debt_rows
    first_data_row = 7
    assert debt.cell(row=first_data_row, column=columns["Opening debt (RM)"]).value == pytest.approx(
        result.capital.debt_rm
    )
    principal_total = 0.0
    for index, expected in enumerate(debt_rows):
        row = first_data_row + index
        principal_total += expected.principal_rm
        assert debt.cell(row=row, column=columns["Year"]).value == expected.year
        assert debt.cell(row=row, column=columns["Interest (RM)"]).value == pytest.approx(
            expected.interest_rm
        )
        assert debt.cell(row=row, column=columns["Principal (RM)"]).value == pytest.approx(
            expected.principal_rm
        )
        assert debt.cell(row=row, column=columns["Debt service (RM)"]).value == pytest.approx(
            expected.debt_service_rm
        )
        assert debt.cell(row=row, column=columns["Closing debt (RM)"]).value == pytest.approx(
            expected.debt_closing_rm
        )
        assert debt.cell(row=row, column=columns["DSCR (x)"]).value == pytest.approx(
            expected.dscr
        )
    last_row = first_data_row + len(debt_rows) - 1
    assert principal_total == pytest.approx(result.capital.debt_rm)
    assert debt.cell(row=last_row, column=columns["Closing debt (RM)"]).value == pytest.approx(
        0.0, abs=1e-6
    )
    assert debt.max_row == 6 + len(debt_rows)


def test_sensitivity_sheet_matches_engine_tables(registry: Registry) -> None:
    base = dict(registry.defaults)
    workbook = load_report(
        build_excel_report(base, registry, SCENARIOS_BY_ID["base"])
    )
    sensitivity = workbook["Sensitivity"]
    tornado_result = tornado(base, metric="project_npv", registry=registry)
    capex_table = two_way_table(
        base, "tariff", "capex", metric="project_npv", registry=registry
    )
    yield_table = two_way_table(
        base, "tariff", "yield", metric="project_npv", registry=registry
    )

    assert sensitivity["B4"].value == "Project NPV"
    assert sensitivity["B5"].value == pytest.approx(tornado_result.base_metric)

    one_way_header = find_label(sensitivity, "One-way sensitivity") + 1
    assert sensitivity.cell(row=one_way_header, column=3).value == "Low outcome (RM)"
    assert sensitivity.cell(row=one_way_header, column=6).value == "Swing (RM)"
    for index, bar in enumerate(tornado_result.bars):
        row = one_way_header + 1 + index
        assert sensitivity.cell(row=row, column=1).value == bar.label
        assert sensitivity.cell(row=row, column=2).value == bar.low_case
        assert sensitivity.cell(row=row, column=3).value == pytest.approx(bar.low_metric)
        assert sensitivity.cell(row=row, column=4).value == bar.high_case
        assert sensitivity.cell(row=row, column=5).value == pytest.approx(bar.high_metric)
        assert sensitivity.cell(row=row, column=6).value == pytest.approx(bar.swing)

    for title, table in (
        ("Tariff x CAPEX", capex_table),
        ("Tariff x Specific yield", yield_table),
    ):
        title_row = find_label(sensitivity, title)
        table_header = title_row + 1
        assert [
            sensitivity.cell(row=table_header, column=column).value
            for column in range(2, 7)
        ] == [pct_label(change) for change in table.column_changes_pct]
        for row_index, expected_row in enumerate(table.cells):
            row = table_header + 1 + row_index
            assert sensitivity.cell(row=row, column=1).value == pct_label(
                table.row_changes_pct[row_index]
            )
            for column_index, expected in enumerate(expected_row):
                assert sensitivity.cell(
                    row=row, column=2 + column_index
                ).value == pytest.approx(expected)


def test_conservative_scenario_and_equity_irr_metric(registry: Registry) -> None:
    base = dict(registry.defaults)
    scenario = SCENARIOS_BY_ID["conservative"]
    active = apply_scenario(base, scenario, registry)
    result = run_model(active, registry)
    workbook = load_report(
        build_excel_report(base, registry, scenario, metric="equity_irr")
    )
    summary = workbook["Summary"]
    assumptions = workbook["Assumptions"]
    sensitivity = workbook["Sensitivity"]

    assert summary.cell(row=find_label(summary, "Scenario"), column=2).value == "Conservative"
    assert summary.cell(row=find_label(summary, "Sensitivity metric"), column=2).value == "Equity IRR"
    assert summary.cell(row=find_label(summary, "Equity IRR"), column=2).value == pytest.approx(
        result.metrics.equity_irr_pct
    )
    assert summary.cell(
        row=find_label(summary, "Breakeven tariff - project NPV = 0"), column=2
    ).value == pytest.approx(result.metrics.breakeven_tariff_npv_rm_per_kwh)

    rows = {
        assumptions.cell(row=row, column=2).value: row
        for row in range(5, assumptions.max_row + 1)
    }
    tariff = assumptions.cell(row=rows["ppa_tariff_rm_per_kwh"], column=6).value
    assert tariff == pytest.approx(active["ppa_tariff_rm_per_kwh"])
    assert assumptions.cell(row=rows["ppa_tariff_rm_per_kwh"], column=5).value == pytest.approx(
        base["ppa_tariff_rm_per_kwh"]
    )
    assert assumptions.cell(row=rows["epc_cost_rm_per_wp"], column=6).value == pytest.approx(
        active["epc_cost_rm_per_wp"]
    )
    assert assumptions.cell(row=rows["interest_rate_pct_per_year"], column=6).value == pytest.approx(
        active["interest_rate_pct_per_year"]
    )

    assert sensitivity["B4"].value == "Equity IRR"
    assert sensitivity.cell(row=find_label(sensitivity, "One-way sensitivity") + 1, column=3).value == (
        "Low outcome (%)"
    )
    tornado_result = tornado(active, metric="equity_irr", registry=registry)
    first_bar_row = find_label(sensitivity, "One-way sensitivity") + 2
    assert sensitivity.cell(row=first_bar_row, column=6).value == pytest.approx(
        tornado_result.bars[0].swing
    )

    table = two_way_table(
        active, "tariff", "capex", metric="equity_irr", registry=registry
    )
    title_row = find_label(sensitivity, "Tariff x CAPEX")
    centre_row = title_row + 1 + 1 + 2
    centre_column = 2 + 2
    assert sensitivity.cell(row=centre_row, column=centre_column).value == pytest.approx(
        table.cells[2][2]
    )


def test_zero_gearing_uses_na_for_dscr(registry: Registry) -> None:
    values = {**registry.defaults, "gearing_pct": 0.0}
    workbook = load_report(
        build_excel_report(values, registry, SCENARIOS_BY_ID["base"])
    )
    summary = workbook["Summary"]
    assert summary.cell(row=find_label(summary, "Minimum DSCR"), column=2).value == "n/a"
    assert summary.cell(row=find_label(summary, "Average DSCR"), column=2).value == "n/a"
    assert "No debt is modelled" in workbook["Debt Schedule"]["A6"].value


def test_requested_cells_do_not_wrap_text(registry: Registry) -> None:
    workbook = load_report(
        build_excel_report(
            dict(registry.defaults), registry, SCENARIOS_BY_ID["base"]
        )
    )
    unwrapped = {
        "Summary": ["A2", "B5", "B6", "A42", "A43", "A44", "A45"],
        "Assumptions": ["A2"],
    }
    for sheet_name, coordinates in unwrapped.items():
        sheet = workbook[sheet_name]
        for coordinate in coordinates:
            assert sheet[coordinate].alignment.wrap_text is not True
    for row in (2, 5, 42, 43, 44, 45):
        assert workbook["Summary"].row_dimensions[row].height is None


def test_workbook_contains_no_formulas_and_rejects_unknown_metric(
    registry: Registry,
) -> None:
    base = dict(registry.defaults)
    workbook = load_report(
        build_excel_report(base, registry, SCENARIOS_BY_ID["base"])
    )
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    assert not cell.value.startswith("=")

    with pytest.raises(ValueError, match="unsupported metric"):
        build_excel_report(base, registry, SCENARIOS_BY_ID["base"], metric="lcoe")
