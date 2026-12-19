from __future__ import annotations

import pytest

from solar_calc.assumptions import Registry, load_registry
from solar_calc.engine import run_model
from solar_calc.sensitivity import (
    SHOCKS,
    SHOCKS_BY_ID,
    apply_change,
    tornado,
    two_way_table,
)


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry()


@pytest.fixture
def base(registry: Registry) -> dict[str, float | int]:
    return dict(registry.defaults)


def test_apply_change_scales_the_right_parameters(
    base: dict[str, float | int], registry: Registry
) -> None:
    capex = apply_change(base, SHOCKS_BY_ID["capex"], -20.0, registry)
    assert capex["epc_cost_rm_per_wp"] == pytest.approx(base["epc_cost_rm_per_wp"] * 0.8)
    assert capex["grid_connection_cost_rm_per_wp"] == pytest.approx(
        base["grid_connection_cost_rm_per_wp"] * 0.8
    )
    assert capex["development_cost_rm_per_wp"] == pytest.approx(
        base["development_cost_rm_per_wp"] * 0.8
    )
    assert capex["capacity_mwp"] == base["capacity_mwp"]

    opex = apply_change(base, SHOCKS_BY_ID["opex"], 20.0, registry)
    assert opex["om_cost_rm_per_mwp_year"] == pytest.approx(
        base["om_cost_rm_per_mwp_year"] * 1.2
    )
    assert opex["land_and_admin_cost_rm_per_mwp_year"] == pytest.approx(
        base["land_and_admin_cost_rm_per_mwp_year"] * 1.2
    )
    assert opex["insurance_pct_of_project_cost_per_year"] == pytest.approx(
        base["insurance_pct_of_project_cost_per_year"] * 1.2
    )
    assert opex["replacement_cost_rm_per_mwp"] == base["replacement_cost_rm_per_mwp"]

    interest = apply_change(base, SHOCKS_BY_ID["interest_rate"], 2.0, registry)
    assert interest["interest_rate_pct_per_year"] == pytest.approx(
        base["interest_rate_pct_per_year"] + 2.0
    )
    assert interest["gearing_pct"] == base["gearing_pct"]

    unchanged = apply_change(base, SHOCKS_BY_ID["tariff"], 0.0, registry)
    assert unchanged == base


def test_apply_change_clips_to_the_registry_bounds(
    base: dict[str, float | int], registry: Registry
) -> None:
    low_tariff = {**base, "ppa_tariff_rm_per_kwh": 0.05}
    clipped_tariff = apply_change(
        low_tariff, SHOCKS_BY_ID["tariff"], -30.0, registry
    )
    assert clipped_tariff["ppa_tariff_rm_per_kwh"] == pytest.approx(0.05)

    low_interest = {**base, "interest_rate_pct_per_year": 1.0}
    clipped_interest = apply_change(
        low_interest, SHOCKS_BY_ID["interest_rate"], -2.0, registry
    )
    assert clipped_interest["interest_rate_pct_per_year"] == pytest.approx(0.0)


def test_tornado_covers_every_shock_and_ranks_by_swing(
    base: dict[str, float | int], registry: Registry
) -> None:
    result = tornado(base, metric="project_npv", registry=registry)
    base_metric = run_model(
        base, registry, include_breakeven=False
    ).metrics.project_npv_rm

    assert result.metric == "project_npv"
    assert result.base_metric == pytest.approx(base_metric)
    assert {bar.shock_id for bar in result.bars} == set(SHOCKS_BY_ID)
    assert len(result.bars) == len(SHOCKS)

    swings = [bar.swing for bar in result.bars]
    assert all(swing is not None for swing in swings)
    assert swings == sorted(swings, reverse=True)

    by_id = {bar.shock_id: bar for bar in result.bars}
    for shock_id in ("tariff", "yield"):
        bar = by_id[shock_id]
        assert bar.low_metric is not None and bar.high_metric is not None
        assert bar.high_metric > bar.low_metric
    for shock_id in ("capex", "opex"):
        bar = by_id[shock_id]
        assert bar.low_metric is not None and bar.high_metric is not None
        assert bar.high_metric < bar.low_metric

    assert by_id["tariff"].low_case == "Tariff -30%"
    assert by_id["tariff"].high_case == "Tariff +30%"
    assert by_id["interest_rate"].low_case == "Interest rate -2.0 pp"
    assert by_id["interest_rate"].high_case == "Interest rate +2.0 pp"

    # Project NPV is unlevered, and financing cost depends on gearing rather
    # than the interest rate, so an interest-rate shock leaves it unchanged.
    interest_bar = by_id["interest_rate"]
    assert interest_bar.swing == pytest.approx(0.0, abs=1e-6)


def test_equity_irr_tornado_shows_interest_rate_direction(
    base: dict[str, float | int], registry: Registry
) -> None:
    result = tornado(base, metric="equity_irr", registry=registry)
    by_id = {bar.shock_id: bar for bar in result.bars}
    interest = by_id["interest_rate"]

    assert interest.low_metric is not None and interest.high_metric is not None
    assert interest.high_metric < interest.low_metric
    assert interest.swing is not None and interest.swing > 0.0


def test_two_way_table_centres_on_base_and_moves_monotonically(
    base: dict[str, float | int], registry: Registry
) -> None:
    table = two_way_table(
        base,
        row_shock_id="tariff",
        column_shock_id="capex",
        metric="project_npv",
        points=5,
        registry=registry,
    )
    base_metric = run_model(
        base, registry, include_breakeven=False
    ).metrics.project_npv_rm

    assert table.row_label == "Tariff"
    assert table.column_label == "CAPEX"
    assert table.row_changes_pct == pytest.approx((-30.0, -15.0, 0.0, 15.0, 30.0))
    assert table.column_changes_pct == pytest.approx((-20.0, -10.0, 0.0, 10.0, 20.0))
    assert len(table.cells) == 5
    assert all(len(row) == 5 for row in table.cells)
    assert table.cells[2][2] == pytest.approx(base_metric)

    for row in table.cells:
        values = [cell for cell in row if cell is not None]
        assert len(values) == 5
        assert all(values[index] >= values[index + 1] - 1e-6 for index in range(4))

    for column in range(5):
        values = [table.cells[row][column] for row in range(5)]
        assert all(value is not None for value in values)
        assert all(values[row] <= values[row + 1] + 1e-6 for row in range(4))


def test_two_way_equity_irr_centre_matches_base(
    base: dict[str, float | int], registry: Registry
) -> None:
    table = two_way_table(
        base,
        row_shock_id="tariff",
        column_shock_id="yield",
        metric="equity_irr",
        registry=registry,
    )
    base_irr = run_model(
        base, registry, include_breakeven=False
    ).metrics.equity_irr_pct

    assert base_irr is not None
    assert table.cells[2][2] == pytest.approx(base_irr)


def test_sensitivity_rejects_invalid_requests(
    base: dict[str, float | int], registry: Registry
) -> None:
    with pytest.raises(ValueError, match="unknown metric"):
        tornado(base, metric="not_a_metric", registry=registry)
    with pytest.raises(ValueError, match="relative percentage shocks"):
        two_way_table(base, "interest_rate", "capex", registry=registry)
    with pytest.raises(ValueError, match="different parameters"):
        two_way_table(base, "tariff", "tariff", registry=registry)
    with pytest.raises(ValueError, match="at least 2"):
        two_way_table(base, "tariff", "capex", points=1, registry=registry)
    with pytest.raises(ValueError, match="unknown shock id"):
        two_way_table(base, "not_a_shock", "capex", registry=registry)
