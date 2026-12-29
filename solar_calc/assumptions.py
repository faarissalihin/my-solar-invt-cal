"""Parameter registry and input validation.

This module is the single source of truth for parameter IDs, labels, units,
ranges, reviewed defaults and source metadata. Values are stored in the unit
declared by the registry; percentage parameters use percentage points
(5.0 means 5%).

No financial calculations live here.
"""

from __future__ import annotations

import math
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "0.2"
DEFAULT_REGISTRY_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "defaults.toml"
)

_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_KINDS = {"int", "float"}

Value = int | float


class SchemaError(ValueError):
    """Raised when the parameter registry itself is malformed."""


class AssumptionValidationError(ValueError):
    """Raised when input values violate the parameter contract."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class Parameter:
    id: str
    category: str
    label: str
    unit: str
    kind: str
    default: Value
    min: Value
    max: Value
    note: str
    source: str
    source_url: str


@dataclass(frozen=True)
class Registry:
    schema_version: str
    status: str
    reviewed: str
    parameters: tuple[Parameter, ...]

    @property
    def by_id(self) -> dict[str, Parameter]:
        return {parameter.id: parameter for parameter in self.parameters}

    @property
    def defaults(self) -> dict[str, Value]:
        return {parameter.id: parameter.default for parameter in self.parameters}


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _registry_number(
    value: Any, parameter_id: str, field: str, kind: str
) -> Value:
    if not _is_finite_number(value):
        raise SchemaError(
            f"parameter {parameter_id!r}: {field} must be a finite number"
        )
    if kind == "int":
        if not isinstance(value, int):
            raise SchemaError(
                f"parameter {parameter_id!r}: {field} must be an integer"
            )
        return value
    return float(value)


def _parameter_from_mapping(raw: Any, position: int) -> Parameter:
    if not isinstance(raw, dict):
        raise SchemaError(f"parameter #{position}: expected a table")

    parameter_id = raw.get("id")
    if not isinstance(parameter_id, str) or not _ID_PATTERN.match(parameter_id):
        raise SchemaError(f"parameter #{position}: invalid or missing id")

    text_fields: dict[str, str] = {}
    for field in ("category", "label", "unit", "note"):
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            raise SchemaError(
                f"parameter {parameter_id!r}: {field} must be a non-empty string"
            )
        text_fields[field] = value

    kind = raw.get("kind")
    if kind not in _KINDS:
        raise SchemaError(
            f"parameter {parameter_id!r}: kind must be 'int' or 'float'"
        )

    default = _registry_number(raw.get("default"), parameter_id, "default", kind)
    lower = _registry_number(raw.get("min"), parameter_id, "min", kind)
    upper = _registry_number(raw.get("max"), parameter_id, "max", kind)
    if lower > upper:
        raise SchemaError(f"parameter {parameter_id!r}: min must not exceed max")
    if not lower <= default <= upper:
        raise SchemaError(
            f"parameter {parameter_id!r}: default must be within [min, max]"
        )

    source = raw.get("source")
    if not isinstance(source, str) or not source.strip():
        raise SchemaError(
            f"parameter {parameter_id!r}: source must be a non-empty string"
        )
    source_url = raw.get("source_url", "")
    if not isinstance(source_url, str):
        raise SchemaError(
            f"parameter {parameter_id!r}: source_url must be a string"
        )
    if source_url and not source_url.startswith(("https://", "http://")):
        raise SchemaError(
            f"parameter {parameter_id!r}: source_url must be an http(s) URL"
        )

    return Parameter(
        id=parameter_id,
        category=text_fields["category"],
        label=text_fields["label"],
        unit=text_fields["unit"],
        kind=kind,
        default=default,
        min=lower,
        max=upper,
        note=text_fields["note"],
        source=source,
        source_url=source_url,
    )


def load_registry(path: str | Path | None = None) -> Registry:
    """Load and validate the parameter registry from a TOML file."""
    registry_path = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
    with registry_path.open("rb") as handle:
        data = tomllib.load(handle)

    schema_version = data.get("schema_version")
    if schema_version != SCHEMA_VERSION:
        raise SchemaError(
            f"unsupported schema_version {schema_version!r}; "
            f"expected {SCHEMA_VERSION!r}"
        )

    status = data.get("status")
    if not isinstance(status, str) or not status.strip():
        raise SchemaError("status must be a non-empty string")

    reviewed = data.get("reviewed")
    if not isinstance(reviewed, str):
        raise SchemaError("reviewed must be an ISO date string")
    try:
        date.fromisoformat(reviewed)
    except ValueError:
        raise SchemaError("reviewed must be an ISO date in YYYY-MM-DD format") from None

    raw_parameters = data.get("parameters")
    if not isinstance(raw_parameters, list) or not raw_parameters:
        raise SchemaError("parameters must be a non-empty array of tables")

    parameters: list[Parameter] = []
    seen: set[str] = set()
    for position, raw in enumerate(raw_parameters, start=1):
        parameter = _parameter_from_mapping(raw, position)
        if parameter.id in seen:
            raise SchemaError(f"duplicate parameter id {parameter.id!r}")
        seen.add(parameter.id)
        parameters.append(parameter)

    return Registry(
        schema_version=schema_version,
        status=status,
        reviewed=reviewed,
        parameters=tuple(parameters),
    )


def validate_values(
    values: Mapping[str, Any], registry: Registry
) -> dict[str, Value]:
    """Validate a complete set of input values and return them normalised.

    Integer parameters accept whole-valued floats because spreadsheet tools
    commonly return numbers as floats. Fractional values are rejected.
    """
    errors: list[str] = []
    cleaned: dict[str, Value] = {}
    by_id = registry.by_id

    for parameter_id, parameter in by_id.items():
        if parameter_id not in values:
            errors.append(f"{parameter_id}: missing")
            continue

        raw = values[parameter_id]
        if not _is_finite_number(raw):
            errors.append(f"{parameter_id}: must be a finite number")
            continue

        if parameter.kind == "int":
            if isinstance(raw, float):
                if not raw.is_integer():
                    errors.append(f"{parameter_id}: must be a whole number")
                    continue
                value: Value = int(raw)
            else:
                value = raw
        else:
            value = float(raw)

        if value < parameter.min or value > parameter.max:
            errors.append(
                f"{parameter_id}: must be between {parameter.min:g} and "
                f"{parameter.max:g} {parameter.unit}"
            )
            continue
        cleaned[parameter_id] = value

    for parameter_id in sorted(set(values) - set(by_id)):
        errors.append(f"{parameter_id}: unknown parameter")

    if not errors and cleaned["debt_tenor_years"] > cleaned["ppa_term_years"]:
        errors.append("debt_tenor_years: must not exceed ppa_term_years")

    if errors:
        raise AssumptionValidationError(errors)

    return {parameter_id: cleaned[parameter_id] for parameter_id in by_id}
