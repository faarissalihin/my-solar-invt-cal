from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from solar_calc.assumptions import load_registry

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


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
    assert len(at.download_button) == 1
    assert at.download_button[0].label == "Download Excel report"
    assert at.download_button[0].url.endswith(".xlsx")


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
