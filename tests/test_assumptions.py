from __future__ import annotations

from pathlib import Path

import pytest

from solar_calc.assumptions import (
    AssumptionValidationError,
    Registry,
    SchemaError,
    load_registry,
    validate_values,
)

REGISTRY_HEADER = (
    'schema_version = "0.2"\nstatus = "test"\nreviewed = "2026-12-29"\n'
)

REGISTRY_ENTRY = """
[[parameters]]
id = "{id}"
category = "Test"
label = "Test parameter"
unit = "units"
kind = "{kind}"
default = {default}
min = {min}
max = {max}
note = "Test parameter"
source = "Test source"
"""


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry()


def write_registry(tmp_path: Path, *entries: str) -> Path:
    path = tmp_path / "registry.toml"
    path.write_text(REGISTRY_HEADER + "".join(entries), encoding="utf-8")
    return path


def test_registry_locks_ids_order_and_categories(registry: Registry) -> None:
    ids = [parameter.id for parameter in registry.parameters]
    assert len(ids) == len(set(ids)) == 22
    assert registry.schema_version == "0.2"
    assert registry.status == "reviewed"
    assert registry.reviewed == "2026-12-29"
    assert ids[0] == "capacity_mwp"
    assert ids[-1] == "equity_hurdle_rate_pct"
    assert list(dict.fromkeys(p.category for p in registry.parameters)) == [
        "Plant",
        "Energy",
        "Revenue",
        "CAPEX",
        "OPEX",
        "Financing",
        "Economics",
    ]


def test_defaults_satisfy_the_contract(registry: Registry) -> None:
    assert validate_values(registry.defaults, registry) == registry.defaults


def test_every_parameter_declares_its_source(registry: Registry) -> None:
    for parameter in registry.parameters:
        assert parameter.source.strip()
        assert parameter.source_url == "" or parameter.source_url.startswith(
            ("https://", "http://")
        )


def test_missing_and_unknown_parameters_are_reported(registry: Registry) -> None:
    values = dict(registry.defaults)
    del values["capacity_mwp"]
    values["not_a_parameter"] = 1

    with pytest.raises(AssumptionValidationError) as exc_info:
        validate_values(values, registry)

    assert "capacity_mwp: missing" in exc_info.value.errors
    assert "not_a_parameter: unknown parameter" in exc_info.value.errors


@pytest.mark.parametrize(
    ("parameter_id", "value"),
    [
        ("capacity_mwp", 0.0),
        ("capacity_mwp", 501.0),
        ("ppa_term_years", 9),
        ("gearing_pct", 95.0),
    ],
)
def test_values_outside_the_allowed_range_are_rejected(
    registry: Registry, parameter_id: str, value: float
) -> None:
    values = dict(registry.defaults)
    values[parameter_id] = value

    with pytest.raises(AssumptionValidationError, match=f"{parameter_id}: must be between"):
        validate_values(values, registry)


@pytest.mark.parametrize("value", [True, "30", None, float("nan"), float("inf")])
def test_non_finite_or_non_numeric_values_are_rejected(
    registry: Registry, value: object
) -> None:
    values = dict(registry.defaults)
    values["capacity_mwp"] = value

    with pytest.raises(
        AssumptionValidationError, match="capacity_mwp: must be a finite number"
    ):
        validate_values(values, registry)


def test_whole_valued_float_is_accepted_for_an_integer_parameter(
    registry: Registry,
) -> None:
    values = dict(registry.defaults)
    values["debt_tenor_years"] = 15.0

    cleaned = validate_values(values, registry)

    assert cleaned["debt_tenor_years"] == 15
    assert isinstance(cleaned["debt_tenor_years"], int)


def test_fractional_value_is_rejected_for_an_integer_parameter(
    registry: Registry,
) -> None:
    values = dict(registry.defaults)
    values["debt_tenor_years"] = 15.5

    with pytest.raises(
        AssumptionValidationError, match="debt_tenor_years: must be a whole number"
    ):
        validate_values(values, registry)


def test_debt_tenor_cannot_exceed_the_ppa_term(registry: Registry) -> None:
    values = dict(registry.defaults)
    values["ppa_term_years"] = 15
    values["debt_tenor_years"] = 16

    with pytest.raises(
        AssumptionValidationError,
        match="debt_tenor_years: must not exceed ppa_term_years",
    ):
        validate_values(values, registry)


def test_registry_rejects_duplicate_ids(tmp_path: Path) -> None:
    entry = REGISTRY_ENTRY.format(
        id="sample", kind="float", default="1.0", min="0.0", max="2.0"
    )

    with pytest.raises(SchemaError, match="duplicate parameter id 'sample'"):
        load_registry(write_registry(tmp_path, entry, entry))


def test_registry_rejects_a_default_outside_its_range(tmp_path: Path) -> None:
    entry = REGISTRY_ENTRY.format(
        id="sample", kind="int", default="3", min="0", max="2"
    )

    with pytest.raises(SchemaError, match="default must be within"):
        load_registry(write_registry(tmp_path, entry))


def test_registry_rejects_missing_source(tmp_path: Path) -> None:
    entry = REGISTRY_ENTRY.format(
        id="sample", kind="float", default="1.0", min="0.0", max="2.0"
    ).replace('source = "Test source"\n', "")

    with pytest.raises(SchemaError, match="source must be a non-empty string"):
        load_registry(write_registry(tmp_path, entry))


def test_registry_rejects_invalid_source_url(tmp_path: Path) -> None:
    entry = REGISTRY_ENTRY.format(
        id="sample", kind="float", default="1.0", min="0.0", max="2.0"
    ) + 'source_url = "ftp://example.com/source"\n'

    with pytest.raises(SchemaError, match="source_url must be an http"):
        load_registry(write_registry(tmp_path, entry))


def test_registry_rejects_invalid_reviewed_date(tmp_path: Path) -> None:
    entry = REGISTRY_ENTRY.format(
        id="sample", kind="float", default="1.0", min="0.0", max="2.0"
    )
    path = tmp_path / "registry.toml"
    path.write_text(
        REGISTRY_HEADER.replace("2026-12-29", "29-12-2026") + entry,
        encoding="utf-8",
    )

    with pytest.raises(SchemaError, match="ISO date"):
        load_registry(path)
