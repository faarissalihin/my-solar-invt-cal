"""Deterministic sensitivity analysis built on the main engine.

Shock values are clipped to the parameter ranges in the registry, so a
sensitivity case can never bypass the input contract. Labels show the
requested shock; clipping only matters when the base value sits near a bound.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from solar_calc.assumptions import Registry, Value, load_registry, validate_values
from solar_calc.engine import ModelResult, run_model

_RELATIVE_PCT = "relative_pct"
_PERCENTAGE_POINTS = "percentage_points"

_METRIC_FIELDS = {
    "project_npv": "project_npv_rm",
    "project_irr": "project_irr_pct",
    "equity_irr": "equity_irr_pct",
    "lcoe": "lcoe_rm_per_kwh",
    "equity_multiple": "equity_multiple",
    "min_dscr": "min_dscr",
    "average_dscr": "average_dscr",
}


@dataclass(frozen=True)
class Shock:
    id: str
    label: str
    parameters: tuple[str, ...]
    kind: str
    low: float
    high: float


@dataclass(frozen=True)
class TornadoBar:
    shock_id: str
    label: str
    low_case: str
    high_case: str
    low_metric: float | None
    high_metric: float | None
    swing: float | None


@dataclass(frozen=True)
class TornadoResult:
    metric: str
    base_metric: float | None
    bars: tuple[TornadoBar, ...]


@dataclass(frozen=True)
class TwoWayTable:
    row_shock_id: str
    column_shock_id: str
    row_label: str
    column_label: str
    metric: str
    row_changes_pct: tuple[float, ...]
    column_changes_pct: tuple[float, ...]
    cells: tuple[tuple[float | None, ...], ...]


SHOCKS: tuple[Shock, ...] = (
    Shock(
        id="tariff",
        label="Tariff",
        parameters=("ppa_tariff_rm_per_kwh",),
        kind=_RELATIVE_PCT,
        low=-30.0,
        high=30.0,
    ),
    Shock(
        id="capex",
        label="CAPEX",
        parameters=(
            "epc_cost_rm_per_wp",
            "grid_connection_cost_rm_per_wp",
            "development_cost_rm_per_wp",
        ),
        kind=_RELATIVE_PCT,
        low=-20.0,
        high=20.0,
    ),
    Shock(
        id="yield",
        label="Specific yield",
        parameters=("specific_yield_kwh_per_kwp_year",),
        kind=_RELATIVE_PCT,
        low=-10.0,
        high=10.0,
    ),
    Shock(
        id="opex",
        label="OPEX",
        parameters=(
            "om_cost_rm_per_mwp_year",
            "land_and_admin_cost_rm_per_mwp_year",
            "insurance_pct_of_project_cost_per_year",
        ),
        kind=_RELATIVE_PCT,
        low=-20.0,
        high=20.0,
    ),
    Shock(
        id="interest_rate",
        label="Interest rate",
        parameters=("interest_rate_pct_per_year",),
        kind=_PERCENTAGE_POINTS,
        low=-2.0,
        high=2.0,
    ),
)

SHOCKS_BY_ID = {shock.id: shock for shock in SHOCKS}


def _metric(result: ModelResult, metric: str) -> float | None:
    try:
        field = _METRIC_FIELDS[metric]
    except KeyError:
        valid = ", ".join(_METRIC_FIELDS)
        raise ValueError(f"unknown metric {metric!r}; choose one of: {valid}") from None
    return getattr(result.metrics, field)


def _check_metric(metric: str) -> None:
    if metric not in _METRIC_FIELDS:
        valid = ", ".join(_METRIC_FIELDS)
        raise ValueError(f"unknown metric {metric!r}; choose one of: {valid}")


def _case_label(shock: Shock, change: float) -> str:
    if shock.kind == _RELATIVE_PCT:
        return f"{shock.label} {change:+g}%"
    return f"{shock.label} {change:+.1f} pp"


def apply_change(
    base_values: Mapping[str, Any],
    shock: Shock,
    change: float,
    registry: Registry | None = None,
) -> dict[str, Value]:
    """Return a validated input set with one shock applied.

    `change` is a percentage change for relative shocks and a percentage-point
    change for interest-rate shocks.
    """
    active_registry = registry if registry is not None else load_registry()
    base = validate_values(base_values, active_registry)
    by_id = active_registry.by_id
    adjusted = dict(base)

    for parameter_id in shock.parameters:
        parameter = by_id[parameter_id]
        current = base[parameter_id]
        if shock.kind == _RELATIVE_PCT:
            raw = current * (1.0 + change / 100.0)
        else:
            raw = current + change
        adjusted[parameter_id] = min(max(raw, parameter.min), parameter.max)

    return validate_values(adjusted, active_registry)


def tornado(
    base_values: Mapping[str, Any],
    metric: str = "project_npv",
    registry: Registry | None = None,
) -> TornadoResult:
    """Evaluate every predefined shock low and high, ranked by swing."""
    active_registry = registry if registry is not None else load_registry()
    _check_metric(metric)
    base = validate_values(base_values, active_registry)
    base_metric = _metric(
        run_model(base, active_registry, include_breakeven=False), metric
    )

    bars: list[TornadoBar] = []
    for shock in SHOCKS:
        low = run_model(
            apply_change(base, shock, shock.low, active_registry),
            active_registry,
            include_breakeven=False,
        )
        high = run_model(
            apply_change(base, shock, shock.high, active_registry),
            active_registry,
            include_breakeven=False,
        )
        low_metric = _metric(low, metric)
        high_metric = _metric(high, metric)
        swing = (
            abs(high_metric - low_metric)
            if low_metric is not None and high_metric is not None
            else None
        )
        bars.append(
            TornadoBar(
                shock_id=shock.id,
                label=shock.label,
                low_case=_case_label(shock, shock.low),
                high_case=_case_label(shock, shock.high),
                low_metric=low_metric,
                high_metric=high_metric,
                swing=swing,
            )
        )

    bars.sort(key=lambda bar: (bar.swing is None, -(bar.swing or 0.0)))
    return TornadoResult(metric=metric, base_metric=base_metric, bars=tuple(bars))


def _levels(low: float, high: float, points: int) -> tuple[float, ...]:
    return tuple(low + (high - low) * index / (points - 1) for index in range(points))


def two_way_table(
    base_values: Mapping[str, Any],
    row_shock_id: str,
    column_shock_id: str,
    metric: str = "project_npv",
    points: int = 5,
    registry: Registry | None = None,
) -> TwoWayTable:
    """Grid of two relative shocks, with axes expressed as percent changes."""
    active_registry = registry if registry is not None else load_registry()
    _check_metric(metric)
    if points < 2:
        raise ValueError("points must be at least 2")
    try:
        row_shock = SHOCKS_BY_ID[row_shock_id]
        column_shock = SHOCKS_BY_ID[column_shock_id]
    except KeyError as exc:
        raise ValueError(f"unknown shock id: {exc.args[0]!r}") from None
    if (
        row_shock.kind != _RELATIVE_PCT
        or column_shock.kind != _RELATIVE_PCT
    ):
        raise ValueError("two-way tables require relative percentage shocks")
    if set(row_shock.parameters) & set(column_shock.parameters):
        raise ValueError("row and column shocks must affect different parameters")

    base = validate_values(base_values, active_registry)
    row_changes = _levels(row_shock.low, row_shock.high, points)
    column_changes = _levels(column_shock.low, column_shock.high, points)

    cells: list[tuple[float | None, ...]] = []
    for row_change in row_changes:
        row_values = apply_change(base, row_shock, row_change, active_registry)
        row_cells: list[float | None] = []
        for column_change in column_changes:
            case_values = apply_change(
                row_values, column_shock, column_change, active_registry
            )
            result = run_model(
                case_values, active_registry, include_breakeven=False
            )
            row_cells.append(_metric(result, metric))
        cells.append(tuple(row_cells))

    return TwoWayTable(
        row_shock_id=row_shock.id,
        column_shock_id=column_shock.id,
        row_label=row_shock.label,
        column_label=column_shock.label,
        metric=metric,
        row_changes_pct=row_changes,
        column_changes_pct=column_changes,
        cells=tuple(cells),
    )
