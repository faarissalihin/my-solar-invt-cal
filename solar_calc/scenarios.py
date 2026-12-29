"""Named scenario overlays on the base assumptions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from solar_calc.assumptions import Registry, Value, load_registry, validate_values
from solar_calc.engine import ModelResult, run_model
from solar_calc.sensitivity import SHOCKS_BY_ID, apply_change


@dataclass(frozen=True)
class ScenarioOverlay:
    shock_id: str
    change: float


@dataclass(frozen=True)
class Scenario:
    id: str
    label: str
    description: str
    overlays: tuple[ScenarioOverlay, ...]


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        id="base",
        label="Base",
        description="Inputs as entered; no overlay.",
        overlays=(),
    ),
    Scenario(
        id="conservative",
        label="Conservative",
        description="Lower tariff and yield; higher CAPEX, OPEX and interest rate.",
        overlays=(
            ScenarioOverlay("tariff", -10.0),
            ScenarioOverlay("capex", 10.0),
            ScenarioOverlay("yield", -10.0),
            ScenarioOverlay("opex", 10.0),
            ScenarioOverlay("interest_rate", 1.5),
        ),
    ),
    Scenario(
        id="optimistic",
        label="Optimistic",
        description="Higher tariff and yield; lower CAPEX, OPEX and interest rate.",
        overlays=(
            ScenarioOverlay("tariff", 10.0),
            ScenarioOverlay("capex", -10.0),
            ScenarioOverlay("yield", 10.0),
            ScenarioOverlay("opex", -10.0),
            ScenarioOverlay("interest_rate", -1.5),
        ),
    ),
)

SCENARIOS_BY_ID = {scenario.id: scenario for scenario in SCENARIOS}


def overlay_text(scenario: Scenario) -> str:
    """Return a short human-readable summary of the scenario overlays."""
    if not scenario.overlays:
        return "No overlay; inputs are used as entered."
    parts = []
    for overlay in scenario.overlays:
        shock = SHOCKS_BY_ID[overlay.shock_id]
        suffix = "%" if shock.kind == "relative_pct" else " pp"
        parts.append(f"{shock.label} {overlay.change:+g}{suffix}")
    return ", ".join(parts)


def apply_scenario(
    base_values: Mapping[str, Any],
    scenario: Scenario,
    registry: Registry | None = None,
) -> dict[str, Value]:
    """Return validated inputs with every scenario overlay applied."""
    active_registry = registry if registry is not None else load_registry()
    values = validate_values(base_values, active_registry)
    for overlay in scenario.overlays:
        shock = SHOCKS_BY_ID[overlay.shock_id]
        values = apply_change(
            values, shock, overlay.change, active_registry
        )
    return values


def run_scenario(
    base_values: Mapping[str, Any],
    scenario: Scenario,
    registry: Registry | None = None,
) -> ModelResult:
    """Run one named scenario, including breakeven tariff searches."""
    active_registry = registry if registry is not None else load_registry()
    return run_model(
        apply_scenario(base_values, scenario, active_registry),
        active_registry,
    )
