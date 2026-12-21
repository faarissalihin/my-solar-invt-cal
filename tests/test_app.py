from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_foundation_renders_without_exceptions() -> None:
    at = AppTest.from_file(APP_PATH).run()

    assert not at.exception
    assert len(at.metric) == 6
    assert at.metric[0].label == "Total project cost"
    assert at.metric[1].label == "Project NPV"
    assert at.metric[3].label == "Equity IRR"
    assert len(at.sidebar.number_input) == 3
    assert at.dataframe


def test_tariff_input_updates_project_npv() -> None:
    at = AppTest.from_file(APP_PATH).run()
    before = at.metric[1].value

    at.number_input(key="ppa_tariff_rm_per_kwh").set_value(0.30).run()

    assert not at.exception
    assert at.metric[1].value != before
