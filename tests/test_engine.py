from __future__ import annotations

import pytest

from solar_calc.assumptions import (
    AssumptionValidationError,
    Registry,
    load_registry,
)
from solar_calc.engine import ModelResult, run_model


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry()


def inputs(registry: Registry, **overrides: float | int) -> dict[str, float | int]:
    values = dict(registry.defaults)
    values.update(overrides)
    return values


def simple_case(registry: Registry, **overrides: float | int) -> dict[str, float | int]:
    base: dict[str, float | int] = {
        "capacity_mwp": 10.0,
        "ppa_term_years": 10,
        "specific_yield_kwh_per_kwp_year": 2000.0,
        "degradation_rate_pct_per_year": 0.0,
        "ppa_tariff_rm_per_kwh": 0.30,
        "epc_cost_rm_per_wp": 2.0,
        "grid_connection_cost_rm_per_wp": 0.5,
        "development_cost_rm_per_wp": 0.5,
        "contingency_pct": 10.0,
        "financing_cost_pct": 4.0,
        "om_cost_rm_per_mwp_year": 10_000.0,
        "land_and_admin_cost_rm_per_mwp_year": 5_000.0,
        "insurance_pct_of_project_cost_per_year": 0.5,
        "opex_inflation_pct_per_year": 0.0,
        "replacement_cost_rm_per_mwp": 0.0,
        "gearing_pct": 50.0,
        "interest_rate_pct_per_year": 5.0,
        "debt_tenor_years": 5,
        "discount_rate_pct": 8.0,
        "equity_hurdle_rate_pct": 10.0,
    }
    base.update(overrides)
    return inputs(registry, **base)


EPC = 20_000_000.0
GRID = 5_000_000.0
DEVELOPMENT = 5_000_000.0
BASE_CAPEX = EPC + GRID + DEVELOPMENT
CAPEX_BEFORE_FINANCING = 33_000_000.0
DEBT = 16_500_000.0 / (1.0 - 0.5 * 0.04)
FINANCING_COST = 0.04 * DEBT
TOTAL_COST = CAPEX_BEFORE_FINANCING + FINANCING_COST
EQUITY = TOTAL_COST - DEBT
ANNUAL_DEBT_SERVICE = DEBT * 0.05 / (1.0 - 1.05**-5)
BASE_OPEX = 10.0 * (10_000.0 + 5_000.0) + 0.005 * TOTAL_COST
YEARLY_REVENUE = 10.0 * 2000.0 * 1_000.0 * 0.30
CFADS = YEARLY_REVENUE - BASE_OPEX
PVAF_8_10 = (1.0 - 1.08**-10) / 0.08


def npv(rate: float, flows: list[float]) -> float:
    return sum(flow / (1.0 + rate) ** year for year, flow in enumerate(flows))


def test_capital_structure_generation_and_first_year() -> None:
    registry = load_registry()
    result = run_model(simple_case(registry), registry)

    capital = result.capital
    assert capital.epc_cost_rm == pytest.approx(EPC)
    assert capital.grid_connection_cost_rm == pytest.approx(GRID)
    assert capital.development_cost_rm == pytest.approx(DEVELOPMENT)
    assert capital.base_capex_rm == pytest.approx(BASE_CAPEX)
    assert capital.contingency_rm == pytest.approx(3_000_000.0)
    assert capital.capex_before_financing_rm == pytest.approx(CAPEX_BEFORE_FINANCING)
    assert capital.debt_rm == pytest.approx(DEBT)
    assert capital.financing_cost_rm == pytest.approx(FINANCING_COST)
    assert capital.total_project_cost_rm == pytest.approx(TOTAL_COST)
    assert capital.equity_rm == pytest.approx(EQUITY)
    assert capital.annual_debt_service_rm == pytest.approx(ANNUAL_DEBT_SERVICE)
    assert capital.debt_rm + capital.equity_rm == pytest.approx(TOTAL_COST)
    assert capital.debt_rm / capital.total_project_cost_rm == pytest.approx(0.50)

    assert len(result.rows) == 11
    year0 = result.rows[0]
    assert year0.project_fcf_rm == pytest.approx(-TOTAL_COST)
    assert year0.equity_fcf_rm == pytest.approx(-EQUITY)
    assert year0.energy_mwh == 0.0
    assert year0.dscr is None

    year1 = result.rows[1]
    assert year1.energy_mwh == pytest.approx(20_000.0)
    assert year1.revenue_rm == pytest.approx(YEARLY_REVENUE)
    assert year1.opex_rm == pytest.approx(BASE_OPEX)
    assert year1.replacement_rm == 0.0
    assert year1.reserve_contribution_rm == 0.0
    assert year1.cfads_rm == pytest.approx(CFADS)
    assert year1.debt_opening_rm == pytest.approx(DEBT)
    assert year1.interest_rm == pytest.approx(DEBT * 0.05)
    assert year1.principal_rm == pytest.approx(ANNUAL_DEBT_SERVICE - DEBT * 0.05)
    assert year1.debt_service_rm == pytest.approx(ANNUAL_DEBT_SERVICE)
    assert year1.debt_closing_rm == pytest.approx(DEBT - year1.principal_rm)
    assert year1.project_fcf_rm == pytest.approx(CFADS)
    assert year1.equity_fcf_rm == pytest.approx(CFADS - ANNUAL_DEBT_SERVICE)
    assert year1.dscr == pytest.approx(CFADS / ANNUAL_DEBT_SERVICE)


def test_debt_schedule_amortises_to_zero() -> None:
    registry = load_registry()
    result = run_model(simple_case(registry), registry)

    debt_rows = [row for row in result.rows if row.year >= 1]
    first_five = debt_rows[:5]
    assert all(row.debt_service_rm == pytest.approx(ANNUAL_DEBT_SERVICE) for row in first_five)
    assert sum(row.principal_rm for row in first_five) == pytest.approx(DEBT)
    assert first_five[-1].debt_closing_rm == pytest.approx(0.0, abs=1e-6)

    for row in debt_rows[5:]:
        assert row.debt_opening_rm == 0.0
        assert row.interest_rm == 0.0
        assert row.principal_rm == 0.0
        assert row.debt_service_rm == 0.0
        assert row.dscr is None
        assert row.equity_fcf_rm == pytest.approx(row.cfads_rm)

    for row in debt_rows:
        assert row.project_fcf_rm == pytest.approx(
            row.equity_fcf_rm
            + row.debt_service_rm
            + row.reserve_closing_rm
        )

    assert result.metrics.min_dscr == pytest.approx(CFADS / ANNUAL_DEBT_SERVICE)
    assert result.metrics.average_dscr == pytest.approx(CFADS / ANNUAL_DEBT_SERVICE)


def test_metrics_match_hand_calculations() -> None:
    registry = load_registry()
    result = run_model(simple_case(registry), registry)
    metrics = result.metrics
    flows = list(result.project_flows)
    equity_flows = list(result.equity_flows)

    expected_npv = -TOTAL_COST + CFADS * PVAF_8_10
    expected_lcoe = (TOTAL_COST + BASE_OPEX * PVAF_8_10) / (20_000_000.0 * PVAF_8_10)
    expected_multiple = (
        5 * (CFADS - ANNUAL_DEBT_SERVICE) + 5 * CFADS
    ) / EQUITY
    expected_project_payback = 5.0 + (TOTAL_COST - 5.0 * CFADS) / CFADS

    assert metrics.first_year_energy_mwh == pytest.approx(20_000.0)
    assert metrics.lifetime_energy_mwh == pytest.approx(200_000.0)
    assert metrics.capacity_factor_pct == pytest.approx(
        20_000.0 / (10.0 * 8_760.0) * 100.0
    )
    assert metrics.project_npv_rm == pytest.approx(expected_npv)
    assert metrics.lcoe_rm_per_kwh == pytest.approx(expected_lcoe)
    assert metrics.equity_multiple == pytest.approx(expected_multiple)
    assert metrics.project_payback_years == pytest.approx(expected_project_payback)

    assert metrics.project_irr_pct is not None
    assert metrics.equity_irr_pct is not None
    assert npv(metrics.project_irr_pct / 100.0, flows) == pytest.approx(0.0, abs=1e-3)
    assert npv(metrics.equity_irr_pct / 100.0, equity_flows) == pytest.approx(
        0.0, abs=1e-3
    )

    assert metrics.breakeven_tariff_npv_rm_per_kwh == pytest.approx(
        expected_lcoe, rel=1e-9
    )
    breakeven_equity = metrics.breakeven_tariff_equity_hurdle_rm_per_kwh
    assert breakeven_equity is not None
    repriced = run_model(
        simple_case(registry, ppa_tariff_rm_per_kwh=breakeven_equity),
        registry,
        include_breakeven=False,
    )
    assert repriced.metrics.equity_irr_pct == pytest.approx(10.0, abs=1e-5)


def test_zero_gearing_has_no_debt_and_defined_payback() -> None:
    registry = load_registry()
    values = simple_case(
        registry,
        gearing_pct=0.0,
        ppa_tariff_rm_per_kwh=0.50,
    )
    result = run_model(values, registry)
    metrics = result.metrics

    assert result.capital.financing_cost_rm == 0.0
    assert result.capital.debt_rm == 0.0
    assert result.capital.total_project_cost_rm == pytest.approx(33_000_000.0)
    assert result.capital.equity_rm == pytest.approx(33_000_000.0)
    assert result.capital.annual_debt_service_rm == 0.0
    assert metrics.min_dscr is None
    assert metrics.average_dscr is None
    assert result.project_flows == result.equity_flows
    assert metrics.project_irr_pct == pytest.approx(metrics.equity_irr_pct)
    assert metrics.project_payback_years == pytest.approx(33_000_000.0 / 9_685_000.0)
    assert metrics.equity_payback_years == pytest.approx(metrics.project_payback_years)


def test_zero_interest_debt_is_repaid_in_equal_principal() -> None:
    registry = load_registry()
    result = run_model(
        simple_case(registry, interest_rate_pct_per_year=0.0), registry
    )

    level_principal = DEBT / 5.0
    first_five = result.rows[1:6]
    assert all(row.interest_rm == 0.0 for row in first_five)
    assert all(row.principal_rm == pytest.approx(level_principal) for row in first_five)
    assert all(row.debt_service_rm == pytest.approx(level_principal) for row in first_five)
    assert first_five[-1].debt_closing_rm == pytest.approx(0.0, abs=1e-6)
    assert result.capital.annual_debt_service_rm == pytest.approx(level_principal)


def test_maintenance_reserve_smooths_replacements_and_reconciles() -> None:
    registry = load_registry()
    values = simple_case(
        registry,
        ppa_term_years=30,
        specific_yield_kwh_per_kwp_year=1000.0,
        degradation_rate_pct_per_year=1.0,
        epc_cost_rm_per_wp=1.0,
        grid_connection_cost_rm_per_wp=0.0,
        development_cost_rm_per_wp=0.0,
        contingency_pct=0.0,
        financing_cost_pct=0.0,
        insurance_pct_of_project_cost_per_year=0.0,
        opex_inflation_pct_per_year=2.0,
        replacement_cost_rm_per_mwp=60_000.0,
        replacement_interval_years=10,
        gearing_pct=0.0,
    )
    result = run_model(values, registry)
    rows = result.rows

    event_10 = 600_000.0 * 1.02**9
    event_20 = 600_000.0 * 1.02**19
    event_30 = 600_000.0 * 1.02**29
    contribution_10 = event_10 / 10.0
    contribution_20 = event_20 / 10.0
    contribution_30 = event_30 / 10.0

    assert result.capital.total_project_cost_rm == pytest.approx(10_000_000.0)
    assert result.capital.equity_rm == pytest.approx(10_000_000.0)

    year1 = rows[1]
    assert year1.energy_mwh == pytest.approx(10_000.0)
    assert year1.revenue_rm == pytest.approx(3_000_000.0)
    assert year1.opex_rm == pytest.approx(150_000.0)
    assert year1.replacement_rm == 0.0
    assert year1.reserve_contribution_rm == pytest.approx(contribution_10)
    assert year1.reserve_closing_rm == pytest.approx(contribution_10)
    assert year1.cfads_rm == pytest.approx(2_850_000.0 - contribution_10)
    assert year1.project_fcf_rm == pytest.approx(2_850_000.0)
    assert year1.equity_fcf_rm == pytest.approx(year1.cfads_rm)

    year3 = rows[3]
    assert year3.energy_mwh == pytest.approx(10_000.0 * 0.99**2)
    assert year3.opex_rm == pytest.approx(150_000.0 * 1.02**2)
    assert year3.reserve_closing_rm == pytest.approx(3.0 * contribution_10)

    year10 = rows[10]
    assert year10.replacement_rm == pytest.approx(event_10)
    assert year10.reserve_contribution_rm == pytest.approx(contribution_10)
    assert year10.reserve_closing_rm == pytest.approx(0.0, abs=1e-6)
    assert year10.project_fcf_rm == pytest.approx(
        year10.revenue_rm - year10.opex_rm - event_10
    )

    assert rows[11].reserve_contribution_rm == pytest.approx(contribution_20)
    assert rows[20].reserve_closing_rm == pytest.approx(0.0, abs=1e-6)
    assert rows[21].reserve_contribution_rm == pytest.approx(contribution_30)
    assert rows[30].reserve_closing_rm == pytest.approx(0.0, abs=1e-6)

    previous_reserve = 0.0
    for row in rows[1:]:
        assert row.replacement_rm == 0.0 or row.year % 10 == 0
        assert row.reserve_closing_rm >= -1e-6
        assert row.cfads_rm == pytest.approx(
            row.revenue_rm - row.opex_rm - row.reserve_contribution_rm
        )
        assert row.project_fcf_rm == pytest.approx(
            row.revenue_rm - row.opex_rm - row.replacement_rm
        )
        assert row.equity_fcf_rm == pytest.approx(row.cfads_rm)
        assert row.project_fcf_rm == pytest.approx(
            row.equity_fcf_rm
            + row.debt_service_rm
            + row.reserve_closing_rm
            - previous_reserve
        )
        previous_reserve = row.reserve_closing_rm

    assert result.metrics.min_dscr is None
    assert result.metrics.project_irr_pct is not None


def test_dscr_shortfall_is_visible_and_funded_by_equity() -> None:
    registry = load_registry()
    result = run_model(
        simple_case(
            registry,
            gearing_pct=80.0,
            ppa_tariff_rm_per_kwh=0.20,
        ),
        registry,
        include_breakeven=False,
    )
    metrics = result.metrics

    shortfall_rows = [
        row for row in result.rows if row.dscr is not None and row.dscr < 1.0
    ]
    assert shortfall_rows
    assert metrics.min_dscr is not None
    assert metrics.min_dscr < 1.0
    assert metrics.min_dscr == pytest.approx(min(row.dscr for row in shortfall_rows))
    for row in shortfall_rows:
        assert row.cfads_rm < row.debt_service_rm
        assert row.equity_fcf_rm == pytest.approx(row.cfads_rm - row.debt_service_rm)
        assert row.equity_fcf_rm < 0.0
    assert metrics.project_irr_pct is not None


def test_non_conventional_cash_flows_report_irr_as_unavailable() -> None:
    registry = load_registry()
    result = run_model(
        simple_case(
            registry,
            gearing_pct=0.0,
            replacement_cost_rm_per_mwp=2_000_000.0,
            replacement_interval_years=5,
        ),
        registry,
        include_breakeven=False,
    )

    signs = [flow > 0.0 for flow in result.project_flows if flow != 0.0]
    assert sum(1 for a, b in zip(signs, signs[1:]) if a != b) > 1
    assert result.metrics.project_irr_pct is None
    assert result.metrics.project_payback_years is None


def test_run_model_rejects_invalid_inputs() -> None:
    registry = load_registry()

    with pytest.raises(AssumptionValidationError, match="capacity_mwp"):
        run_model(inputs(registry, capacity_mwp=0.0), registry)
