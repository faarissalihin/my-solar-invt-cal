from __future__ import annotations

from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from solar_calc.assumptions import load_registry
from solar_calc.excel_import import build_input_template

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def metric_value(at: AppTest, label: str) -> str:
    return next(metric.value for metric in at.metric if metric.label == label)


def test_app_renders_sidebar_tabs_and_scenario_controls() -> None:
    at = AppTest.from_file(APP_PATH).run()
    registry = load_registry()

    assert not at.exception
    assert [tab.label for tab in at.tabs] == [
        "Summary",
        "Cash flow",
        "Sensitivity",
        "Method & sources",
    ]
    assert len(at.metric) == 14
    assert metric_value(at, "Project NPV").startswith("RM ")
    assert metric_value(at, "Project IRR").endswith("%")
    assert metric_value(at, "Minimum DSCR").endswith("x")

    assert len(at.sidebar.number_input) == len(registry.parameters) == 22
    for parameter_id in registry.defaults:
        assert at.number_input(key=parameter_id) is not None
    assert at.radio(key="scenario").value == "base"
    assert at.selectbox(key="sensitivity_metric") is not None
    assert len(at.dataframe) == 5
    assert len(at.download_button) == 2
    downloads = {button.key: button for button in at.download_button}
    assert downloads["download_excel"].label == "Download Excel report"
    assert downloads["download_excel"].url.endswith(".xlsx")
    assert downloads["download_import_template"].label == "Download import template"
    assert downloads["download_import_template"].url.endswith(".xlsx")
    assert len(at.file_uploader) == 1


def test_tariff_input_updates_project_npv() -> None:
    at = AppTest.from_file(APP_PATH).run()
    before = metric_value(at, "Project NPV")

    at.number_input(key="ppa_tariff_rm_per_kwh").set_value(0.30).run()

    assert not at.exception
    assert metric_value(at, "Project NPV") != before


def test_non_quick_input_updates_total_project_cost() -> None:
    at = AppTest.from_file(APP_PATH).run()
    before = metric_value(at, "Total project cost")

    at.number_input(key="epc_cost_rm_per_wp").set_value(3.0).run()

    assert not at.exception
    assert metric_value(at, "Total project cost") != before


def test_reset_button_restores_defaults_and_base_scenario() -> None:
    at = AppTest.from_file(APP_PATH).run()
    initial_cost = metric_value(at, "Total project cost")
    initial_npv = metric_value(at, "Project NPV")

    at.number_input(key="epc_cost_rm_per_wp").set_value(3.0).run()
    at.radio(key="scenario").set_value("optimistic").run()
    assert metric_value(at, "Total project cost") != initial_cost
    assert metric_value(at, "Project NPV") != initial_npv

    at.button[0].click().run()

    assert not at.exception
    assert metric_value(at, "Total project cost") == initial_cost
    assert metric_value(at, "Project NPV") == initial_npv
    assert at.number_input(key="epc_cost_rm_per_wp").value == 1.3
    assert at.radio(key="scenario").value == "base"


def test_scenario_selector_changes_results() -> None:
    at = AppTest.from_file(APP_PATH).run()
    base_npv = metric_value(at, "Project NPV")

    at.radio(key="scenario").set_value("optimistic").run()

    assert not at.exception
    assert metric_value(at, "Project NPV") != base_npv
    assert at.radio(key="scenario").value == "optimistic"


def test_sensitivity_metric_selector_changes_tornado_table() -> None:
    at = AppTest.from_file(APP_PATH).run()
    before = at.dataframe[1].value.loc[0, "Swing"]

    at.selectbox(key="sensitivity_metric").set_value("equity_irr").run()

    assert not at.exception
    after = at.dataframe[1].value.loc[0, "Swing"]
    assert after != before
    assert after.endswith("pp")


def test_cross_field_validation_error_is_shown() -> None:
    at = AppTest.from_file(APP_PATH).run()

    at.number_input(key="ppa_term_years").set_value(10).run()

    assert not at.exception
    assert at.error
    assert "must not exceed ppa_term_years" in at.error[0].value


def edited_template() -> bytes:
    registry = load_registry()
    workbook = load_workbook(BytesIO(build_input_template(registry.defaults, registry)))
    sheet = workbook["Inputs"]
    for row in range(9, sheet.max_row + 1):
        if sheet.cell(row=row, column=1).value == "ppa_tariff_rm_per_kwh":
            sheet.cell(row=row, column=5, value=0.18)
        if sheet.cell(row=row, column=1).value == "epc_cost_rm_per_wp":
            sheet.cell(row=row, column=5, value=1.4)
            break
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_excel_import_previews_applies_and_resets_scenario() -> None:
    at = AppTest.from_file(APP_PATH).run()
    at.radio(key="scenario").set_value("optimistic").run()
    before_npv = metric_value(at, "Project NPV")

    at.file_uploader(key="assumption_upload_0").upload(
        "edited.xlsx", edited_template(), XLSX_MIME
    ).run()

    assert not at.exception
    previews = [
        frame.value
        for frame in at.dataframe
        if "Imported" in frame.value.columns
    ]
    assert previews
    assert set(previews[0]["Imported"]) == {"1.4", "0.18"}

    at.button(key="apply_import").click().run()

    assert not at.exception
    assert at.number_input(key="ppa_tariff_rm_per_kwh").value == 0.18
    assert at.number_input(key="epc_cost_rm_per_wp").value == 1.4
    assert at.radio(key="scenario").value == "base"
    assert metric_value(at, "Project NPV") != before_npv
    assert any("Imported 2 changed parameter(s)" in item.value for item in at.success)
    assert len(at.file_uploader) == 1
    assert at.file_uploader[0].key == "assumption_upload_1"


def test_invalid_import_is_rejected_without_changing_inputs() -> None:
    at = AppTest.from_file(APP_PATH).run()
    registry = load_registry()
    workbook = load_workbook(BytesIO(build_input_template(registry.defaults, registry)))
    sheet = workbook["Inputs"]
    for row in range(9, sheet.max_row + 1):
        if sheet.cell(row=row, column=1).value == "gearing_pct":
            sheet.cell(row=row, column=5, value=95.0)
            break
    buffer = BytesIO()
    workbook.save(buffer)

    at.file_uploader(key="assumption_upload_0").upload(
        "invalid.xlsx", buffer.getvalue(), XLSX_MIME
    ).run()

    assert not at.exception
    assert at.error
    assert "gearing_pct" in at.error[0].value
    assert not any(button.key == "apply_import" for button in at.button)
    assert at.number_input(key="gearing_pct").value == 75.0
