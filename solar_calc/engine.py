"""Pre-tax cash-flow engine for a single grid-connected solar farm.

The formulas follow docs/methodology.md. `run_model` is the public entry point:
it validates inputs, builds the annual cash-flow and debt schedules, and
returns capital, cash-flow and metric results.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from solar_calc.assumptions import Registry, Value, load_registry, validate_values

_MAX_IRR_RATE = 1_000_000.0
_MAX_TARIFF = 1_000_000.0
_RATE_TOLERANCE = 1e-13
_TARIFF_TOLERANCE = 1e-12


@dataclass(frozen=True)
class CapitalSummary:
    epc_cost_rm: float
    grid_connection_cost_rm: float
    development_cost_rm: float
    base_capex_rm: float
    contingency_rm: float
    capex_before_financing_rm: float
    financing_cost_rm: float
    total_project_cost_rm: float
    debt_rm: float
    equity_rm: float
    annual_debt_service_rm: float


@dataclass(frozen=True)
class CashFlowRow:
    year: int
    energy_mwh: float
    revenue_rm: float
    opex_rm: float
    replacement_rm: float
    reserve_contribution_rm: float
    reserve_closing_rm: float
    cfads_rm: float
    debt_opening_rm: float
    interest_rm: float
    principal_rm: float
    debt_service_rm: float
    debt_closing_rm: float
    dscr: float | None
    project_fcf_rm: float
    equity_fcf_rm: float


@dataclass(frozen=True)
class Metrics:
    first_year_energy_mwh: float
    lifetime_energy_mwh: float
    capacity_factor_pct: float
    project_npv_rm: float
    project_irr_pct: float | None
    equity_irr_pct: float | None
    lcoe_rm_per_kwh: float
    equity_multiple: float
    project_payback_years: float | None
    equity_payback_years: float | None
    min_dscr: float | None
    average_dscr: float | None
    breakeven_tariff_npv_rm_per_kwh: float | None = None
    breakeven_tariff_equity_hurdle_rm_per_kwh: float | None = None


@dataclass(frozen=True)
class ModelResult:
    inputs: dict[str, Value]
    capital: CapitalSummary
    rows: tuple[CashFlowRow, ...]
    metrics: Metrics

    @property
    def project_flows(self) -> tuple[float, ...]:
        return tuple(row.project_fcf_rm for row in self.rows)

    @property
    def equity_flows(self) -> tuple[float, ...]:
        return tuple(row.equity_fcf_rm for row in self.rows)


def _npv(rate: float, flows: Sequence[float]) -> float:
    return sum(flow / (1.0 + rate) ** year for year, flow in enumerate(flows))


def _irr(flows: Sequence[float]) -> float | None:
    """Return the unique IRR for a conventional cash flow, else None.

    A conventional series starts negative and changes sign once. Series with
    no sign change or more than one sign change are reported as unavailable.
    """
    non_zero = [flow for flow in flows if flow != 0.0]
    if len(non_zero) < 2 or non_zero[0] >= 0.0:
        return None
    sign_changes = sum(
        1
        for previous, current in itertools.pairwise(non_zero)
        if (previous > 0.0) != (current > 0.0)
    )
    if sign_changes != 1:
        return None

    def npv(rate: float) -> float:
        return _npv(rate, flows)

    low = -0.999999
    if npv(low) <= 0.0:
        return None

    high = 1.0
    while npv(high) > 0.0:
        high = high * 2.0 + 1.0
        if high > _MAX_IRR_RATE:
            return None

    for _ in range(200):
        mid = (low + high) / 2.0
        if npv(mid) > 0.0:
            low = mid
        else:
            high = mid
        if high - low < _RATE_TOLERANCE:
            break
    return (low + high) / 2.0


def _payback(flows: Sequence[float]) -> float | None:
    cumulative = 0.0
    for year, flow in enumerate(flows):
        previous = cumulative
        cumulative += flow
        if year > 0 and previous < 0.0 <= cumulative and flow > 0.0:
            return (year - 1) + (-previous / flow)
    return None


def _solve_nonnegative(
    objective: Callable[[float], float], initial_high: float
) -> float | None:
    """Find a root on the non-negative tariff axis by bisection."""
    low = 0.0
    low_value = objective(low)
    if low_value == 0.0:
        return low
    if low_value > 0.0:
        return None

    high = initial_high
    while objective(high) < 0.0:
        high *= 2.0
        if high > _MAX_TARIFF:
            return None

    for _ in range(100):
        mid = (low + high) / 2.0
        if objective(mid) < 0.0:
            low = mid
        else:
            high = mid
        if high - low < _TARIFF_TOLERANCE:
            break
    return (low + high) / 2.0


def _evaluate(values: Mapping[str, Value]) -> ModelResult:
    """Evaluate one already-validated input set without breakeven searches."""
    capacity = values["capacity_mwp"]
    specific_yield = values["specific_yield_kwh_per_kwp_year"]
    degradation = values["degradation_rate_pct_per_year"] / 100.0
    tariff = values["ppa_tariff_rm_per_kwh"]
    term = values["ppa_term_years"]

    epc = values["epc_cost_rm_per_wp"] * capacity * 1_000_000.0
    grid = values["grid_connection_cost_rm_per_wp"] * capacity * 1_000_000.0
    development = values["development_cost_rm_per_wp"] * capacity * 1_000_000.0
    base_capex = epc + grid + development
    contingency = values["contingency_pct"] / 100.0 * base_capex
    capex_before_financing = base_capex + contingency

    gearing = values["gearing_pct"] / 100.0
    financing_rate = values["financing_cost_pct"] / 100.0
    debt = (
        gearing * capex_before_financing / (1.0 - gearing * financing_rate)
    )
    financing_cost = financing_rate * debt
    total_project_cost = capex_before_financing + financing_cost
    equity = total_project_cost - debt

    inflation = values["opex_inflation_pct_per_year"] / 100.0
    base_opex = (
        capacity
        * (
            values["om_cost_rm_per_mwp_year"]
            + values["land_and_admin_cost_rm_per_mwp_year"]
        )
        + values["insurance_pct_of_project_cost_per_year"]
        / 100.0
        * total_project_cost
    )
    replacement_cost = capacity * values["replacement_cost_rm_per_mwp"]
    replacement_interval = values["replacement_interval_years"]

    # Each replacement is funded by equal contributions over its cycle. If a
    # replacement would fall after the horizon, no reserve is raised for it.
    replacement_events = {
        event_year: replacement_cost * (1.0 + inflation) ** (event_year - 1)
        for event_year in range(replacement_interval, term + 1, replacement_interval)
    }
    reserve_contributions: dict[int, float] = {}
    for event_year, event_cost in replacement_events.items():
        for contribution_year in range(
            event_year - replacement_interval + 1, event_year + 1
        ):
            reserve_contributions[contribution_year] = (
                event_cost / replacement_interval
            )
    reserve_balance = 0.0

    interest_rate = values["interest_rate_pct_per_year"] / 100.0
    tenor = values["debt_tenor_years"]
    if debt > 0.0:
        if interest_rate > 0.0:
            annual_debt_service = (
                debt
                * interest_rate
                / (1.0 - (1.0 + interest_rate) ** (-tenor))
            )
        else:
            annual_debt_service = debt / tenor
    else:
        annual_debt_service = 0.0

    opening_balance = debt
    energy_values: list[float] = []
    rows: list[CashFlowRow] = [
        CashFlowRow(
            year=0,
            energy_mwh=0.0,
            revenue_rm=0.0,
            opex_rm=0.0,
            replacement_rm=0.0,
            reserve_contribution_rm=0.0,
            reserve_closing_rm=0.0,
            cfads_rm=0.0,
            debt_opening_rm=0.0,
            interest_rm=0.0,
            principal_rm=0.0,
            debt_service_rm=0.0,
            debt_closing_rm=0.0,
            dscr=None,
            project_fcf_rm=-total_project_cost,
            equity_fcf_rm=-equity,
        )
    ]

    for year in range(1, term + 1):
        energy = capacity * specific_yield * (1.0 - degradation) ** (year - 1)
        energy_values.append(energy)
        revenue = energy * 1_000.0 * tariff
        escalation = (1.0 + inflation) ** (year - 1)
        opex = base_opex * escalation
        replacement = replacement_events.get(year, 0.0)
        reserve_contribution = reserve_contributions.get(year, 0.0)
        reserve_balance += reserve_contribution - replacement
        cfads = revenue - opex - reserve_contribution
        project_fcf = revenue - opex - replacement

        if debt > 0.0 and year <= tenor:
            opening = opening_balance
            interest = opening * interest_rate
            if year == tenor:
                principal = opening
                debt_service = interest + principal
            else:
                principal = annual_debt_service - interest
                debt_service = annual_debt_service
            closing = opening - principal
            opening_balance = closing
            dscr = cfads / debt_service
        else:
            opening = 0.0
            interest = 0.0
            principal = 0.0
            debt_service = 0.0
            closing = 0.0
            dscr = None

        rows.append(
            CashFlowRow(
                year=year,
                energy_mwh=energy,
                revenue_rm=revenue,
                opex_rm=opex,
                replacement_rm=replacement,
                reserve_contribution_rm=reserve_contribution,
                reserve_closing_rm=reserve_balance,
                cfads_rm=cfads,
                debt_opening_rm=opening,
                interest_rm=interest,
                principal_rm=principal,
                debt_service_rm=debt_service,
                debt_closing_rm=closing,
                dscr=dscr,
                project_fcf_rm=project_fcf,
                equity_fcf_rm=cfads - debt_service,
            )
        )

    project_flows = [row.project_fcf_rm for row in rows]
    equity_flows = [row.equity_fcf_rm for row in rows]

    discount_rate = values["discount_rate_pct"] / 100.0
    project_npv = _npv(discount_rate, project_flows)
    project_irr = _irr(project_flows)
    equity_irr = _irr(equity_flows)

    pv_energy_kwh = sum(
        energy * 1_000.0 / (1.0 + discount_rate) ** year
        for year, energy in enumerate(energy_values, start=1)
    )
    pv_costs = total_project_cost + sum(
        (row.opex_rm + row.replacement_rm)
        / (1.0 + discount_rate) ** row.year
        for row in rows[1:]
    )
    lcoe = pv_costs / pv_energy_kwh

    contributions = sum(-flow for flow in equity_flows if flow < 0.0)
    distributions = sum(flow for flow in equity_flows if flow > 0.0)
    equity_multiple = distributions / contributions

    dscr_values = [row.dscr for row in rows if row.dscr is not None]
    min_dscr = min(dscr_values) if dscr_values else None
    average_dscr = (
        sum(dscr_values) / len(dscr_values) if dscr_values else None
    )

    first_year_energy = energy_values[0]
    metrics = Metrics(
        first_year_energy_mwh=first_year_energy,
        lifetime_energy_mwh=sum(energy_values),
        capacity_factor_pct=first_year_energy / (capacity * 8_760.0) * 100.0,
        project_npv_rm=project_npv,
        project_irr_pct=project_irr * 100.0 if project_irr is not None else None,
        equity_irr_pct=equity_irr * 100.0 if equity_irr is not None else None,
        lcoe_rm_per_kwh=lcoe,
        equity_multiple=equity_multiple,
        project_payback_years=_payback(project_flows),
        equity_payback_years=_payback(equity_flows),
        min_dscr=min_dscr,
        average_dscr=average_dscr,
    )

    capital = CapitalSummary(
        epc_cost_rm=epc,
        grid_connection_cost_rm=grid,
        development_cost_rm=development,
        base_capex_rm=base_capex,
        contingency_rm=contingency,
        capex_before_financing_rm=capex_before_financing,
        financing_cost_rm=financing_cost,
        total_project_cost_rm=total_project_cost,
        debt_rm=debt,
        equity_rm=equity,
        annual_debt_service_rm=annual_debt_service,
    )

    return ModelResult(inputs=dict(values), capital=capital, rows=tuple(rows), metrics=metrics)


def run_model(
    values: Mapping[str, Any],
    registry: Registry | None = None,
    *,
    include_breakeven: bool = True,
) -> ModelResult:
    """Validate inputs and run the full model.

    Set `include_breakeven=False` for sensitivity cases so only the base case
    pays for the two tariff root searches.
    """
    active_registry = registry if registry is not None else load_registry()
    clean = validate_values(values, active_registry)
    result = _evaluate(clean)
    if not include_breakeven:
        return result

    base_tariff = clean["ppa_tariff_rm_per_kwh"]
    initial_high = max(base_tariff, 1.0)
    hurdle_rate = clean["equity_hurdle_rate_pct"] / 100.0

    def at_tariff(tariff: float) -> ModelResult:
        return _evaluate({**clean, "ppa_tariff_rm_per_kwh": tariff})

    breakeven_npv = _solve_nonnegative(
        lambda tariff: at_tariff(tariff).metrics.project_npv_rm,
        initial_high,
    )
    breakeven_equity = _solve_nonnegative(
        lambda tariff: _npv(
            hurdle_rate, at_tariff(tariff).equity_flows
        ),
        initial_high,
    )

    metrics = replace(
        result.metrics,
        breakeven_tariff_npv_rm_per_kwh=breakeven_npv,
        breakeven_tariff_equity_hurdle_rm_per_kwh=breakeven_equity,
    )
    return replace(result, metrics=metrics)
