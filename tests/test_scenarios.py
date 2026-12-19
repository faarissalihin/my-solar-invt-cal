from __future__ import annotations

import pytest

from solar_calc.assumptions import Registry, load_registry
from solar_calc.engine import run_model
from solar_calc.scenarios import (
    SCENARIOS,
    SCENARIOS_BY_ID,
    apply_scenario,
    run_scenario,
)
from solar_calc.sensitivity import SHOCKS_BY_ID


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry()


@pytest.fixture
def base(registry: Registry) -> dict[str, float | int]:
    return dict(registry.defaults)


def test_scenario_definitions_are_valid_and_unique() -> None:
    ids = [scenario.id for scenario in SCENARIOS]
    assert len(ids) == len(set(ids))
    assert set(SCENARIOS_BY_ID) == {"base", "conservative", "optimistic"}
    for scenario in SCENARIOS:
        for overlay in scenario.overlays:
            assert overlay.shock_id in SHOCKS_BY_ID


def test_base_scenario_matches_the_engine(
    base: dict[str, float | int], registry: Registry
) -> None:
    expected = run_model(base, registry, include_breakeven=False).metrics
    actual = run_scenario(
        base, SCENARIOS_BY_ID["base"], registry
    ).metrics

    assert actual.project_npv_rm == pytest.approx(expected.project_npv_rm)
    assert actual.equity_irr_pct == pytest.approx(expected.equity_irr_pct)
    assert actual.breakeven_tariff_npv_rm_per_kwh is not None


def test_conservative_and_optimistic_overlays(
    base: dict[str, float | int], registry: Registry
) -> None:
    values = apply_scenario(base, SCENARIOS_BY_ID["conservative"], registry)

    assert values["ppa_tariff_rm_per_kwh"] == pytest.approx(
        base["ppa_tariff_rm_per_kwh"] * 0.9
    )
    assert values["specific_yield_kwh_per_kwp_year"] == pytest.approx(
        base["specific_yield_kwh_per_kwp_year"] * 0.9
    )
    assert values["epc_cost_rm_per_wp"] == pytest.approx(
        base["epc_cost_rm_per_wp"] * 1.1
    )
    assert values["om_cost_rm_per_mwp_year"] == pytest.approx(
        base["om_cost_rm_per_mwp_year"] * 1.1
    )
    assert values["insurance_pct_of_project_cost_per_year"] == pytest.approx(
        base["insurance_pct_of_project_cost_per_year"] * 1.1
    )
    assert values["interest_rate_pct_per_year"] == pytest.approx(
        base["interest_rate_pct_per_year"] + 1.5
    )
    assert values["capacity_mwp"] == base["capacity_mwp"]


def test_scenarios_are_ordered_from_conservative_to_optimistic(
    base: dict[str, float | int], registry: Registry
) -> None:
    metrics = {
        scenario.id: run_scenario(base, scenario, registry).metrics
        for scenario in SCENARIOS
    }
    conservative = metrics["conservative"]
    centre = metrics["base"]
    optimistic = metrics["optimistic"]

    assert conservative.project_npv_rm < centre.project_npv_rm < optimistic.project_npv_rm

    for metric in ("project_irr_pct", "equity_irr_pct"):
        low = getattr(conservative, metric)
        middle = getattr(centre, metric)
        high = getattr(optimistic, metric)
        assert low is not None and middle is not None and high is not None
        assert low < middle < high

    assert conservative.min_dscr is not None and centre.min_dscr is not None
    assert optimistic.min_dscr is not None
    assert conservative.min_dscr < centre.min_dscr < optimistic.min_dscr
