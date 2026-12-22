from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from solar_calc.assumptions import load_registry

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_foundation_renders_all_registry_inputs() -> None:
    at = AppTest.from_file(APP_PATH).run()
    registry = load_registry()

    assert not at.exception
    assert len(at.metric) == 6
    assert at.metric[0].label == "Total project cost"
    assert at.metric[1].label == "Project NPV"
    assert at.metric[3].label == "Equity IRR"
    assert len(at.sidebar.number_input) == len(registry.parameters) == 22
    for parameter_id in registry.defaults:
        assert at.number_input(key=parameter_id) is not None
    assert at.dataframe


def test_tariff_input_updates_project_npv() -> None:
    at = AppTest.from_file(APP_PATH).run()
    before = at.metric[1].value

    at.number_input(key="ppa_tariff_rm_per_kwh").set_value(0.30).run()

    assert not at.exception
    assert at.metric[1].value != before


def test_non_quick_input_updates_total_project_cost() -> None:
    at = AppTest.from_file(APP_PATH).run()
    before = at.metric[0].value

    at.number_input(key="epc_cost_rm_per_wp").set_value(3.0).run()

    assert not at.exception
    assert at.metric[0].value != before


def test_reset_button_restores_defaults() -> None:
    at = AppTest.from_file(APP_PATH).run()
    initial_cost = at.metric[0].value

    at.number_input(key="epc_cost_rm_per_wp").set_value(3.0).run()
    assert at.metric[0].value != initial_cost

    at.button[0].click().run()

    assert not at.exception
    assert at.metric[0].value == initial_cost
    assert at.number_input(key="epc_cost_rm_per_wp").value == 2.5


def test_cross_field_validation_error_is_shown() -> None:
    at = AppTest.from_file(APP_PATH).run()

    at.number_input(key="ppa_term_years").set_value(10).run()

    assert not at.exception
    assert at.error
    assert "must not exceed ppa_term_years" in at.error[0].value
