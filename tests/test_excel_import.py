from __future__ import annotations

from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from solar_calc.assumptions import Registry, load_registry
from solar_calc.excel_import import (
    INPUT_SHEET,
    MAX_IMPORT_BYTES,
    WorkbookImportError,
    build_input_template,
    diff_values,
    read_input_workbook,
)


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry()


def template_bytes(registry: Registry) -> bytes:
    return build_input_template(registry.defaults, registry)


def open_template(registry: Registry) -> Workbook:
    return load_workbook(BytesIO(template_bytes(registry)))


def row_for(sheet: Worksheet, parameter_id: str) -> int:
    for row in range(9, sheet.max_row + 1):
        if sheet.cell(row=row, column=1).value == parameter_id:
            return row
    raise AssertionError(f"{parameter_id} not found in template")


def to_bytes(workbook: Workbook) -> bytes:
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_template_layout_and_round_trip(registry: Registry) -> None:
    data = template_bytes(registry)
    workbook = load_workbook(BytesIO(data))
    sheet = workbook[INPUT_SHEET]

    assert workbook.sheetnames == ["Inputs", "Instructions"]
    assert "Instructions sheet" in sheet["A3"].value
    instructions = workbook["Instructions"]
    instructions_text = "\n".join(
        str(cell.value)
        for row in instructions.iter_rows()
        for cell in row
        if cell.value is not None
    )
    for phrase in (
        "Only the yellow Value cells in column E are editable",
        "Parameter ID",
        "Schema version (cell B4)",
        "Do not rename the Inputs sheet",
        "debt_tenor_years <= ppa_term_years",
        "macro-enabled workbooks (.xlsm)",
        "files larger than 5 MB",
        "Import is all-or-nothing",
        "scenario resets to Base",
        "Excel formulas are never evaluated",
    ):
        assert phrase in instructions_text

    assert sheet["A4"].value == "Schema version"
    assert sheet["B4"].value == "0.2"
    assert sheet["A5"].value == "Registry reviewed"
    assert sheet["B5"].value == registry.reviewed
    headers = [sheet.cell(row=8, column=column).value for column in range(1, 9)]
    assert headers == [
        "Parameter ID",
        "Category",
        "Parameter",
        "Unit",
        "Value",
        "Min",
        "Max",
        "Note",
    ]
    assert sheet.max_row == 8 + len(registry.parameters) == 30

    for parameter in registry.parameters:
        row = row_for(sheet, parameter.id)
        assert sheet.cell(row=row, column=3).value == parameter.label
        assert sheet.cell(row=row, column=4).value == parameter.unit
        assert sheet.cell(row=row, column=5).value == pytest.approx(parameter.default)

    imported = read_input_workbook(
        data, registry, filename="solar-assumptions-template.xlsx"
    )
    assert imported == registry.defaults
    assert diff_values(registry.defaults, imported, registry) == ()


def test_import_accepts_edited_values_and_reports_differences(
    registry: Registry,
) -> None:
    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    sheet.cell(row=row_for(sheet, "ppa_tariff_rm_per_kwh"), column=5, value=0.18)
    sheet.cell(row=row_for(sheet, "epc_cost_rm_per_wp"), column=5, value=1.4)
    sheet.cell(row=row_for(sheet, "ppa_term_years"), column=5, value=20)

    imported = read_input_workbook(to_bytes(workbook), registry, filename="edited.xlsx")

    assert imported["ppa_tariff_rm_per_kwh"] == pytest.approx(0.18)
    assert imported["epc_cost_rm_per_wp"] == pytest.approx(1.4)
    assert imported["ppa_term_years"] == 20
    changes = diff_values(registry.defaults, imported, registry)
    assert {change.parameter_id for change in changes} == {
        "ppa_tariff_rm_per_kwh",
        "epc_cost_rm_per_wp",
        "ppa_term_years",
    }
    tariff_change = next(
        change for change in changes if change.parameter_id == "ppa_tariff_rm_per_kwh"
    )
    assert tariff_change.current == pytest.approx(0.16)
    assert tariff_change.imported == pytest.approx(0.18)
    assert tariff_change.unit == "RM/kWh"


def test_import_rejects_wrong_schema_version_and_missing_sheet(
    registry: Registry,
) -> None:
    workbook = open_template(registry)
    workbook["Inputs"]["B4"] = "0.1"
    with pytest.raises(WorkbookImportError, match="does not match the required schema"):
        read_input_workbook(to_bytes(workbook), registry, filename="old.xlsx")

    workbook = open_template(registry)
    workbook["Inputs"].title = "Data"
    with pytest.raises(WorkbookImportError, match="must contain an 'Inputs' sheet"):
        read_input_workbook(to_bytes(workbook), registry, filename="renamed.xlsx")


def test_import_rejects_formulas(registry: Registry) -> None:
    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    row = row_for(sheet, "ppa_tariff_rm_per_kwh")
    sheet.cell(row=row, column=5, value="=0.16+0.02")

    with pytest.raises(WorkbookImportError, match="formulas are not allowed"):
        read_input_workbook(to_bytes(workbook), registry, filename="formula.xlsx")


def test_import_rejects_macros_wrong_extension_and_non_workbooks(
    registry: Registry,
) -> None:
    data = template_bytes(registry)

    with pytest.raises(WorkbookImportError, match="Only .xlsx files are accepted"):
        read_input_workbook(data, registry, filename="template.xlsm")

    with ZipFile(BytesIO(data)) as source, ZipFile(
        buffer := BytesIO(), "w"
    ) as target:
        for item in source.infolist():
            target.writestr(item, source.read(item.filename))
        target.writestr("xl/vbaProject.bin", b"not a real macro")
    with pytest.raises(WorkbookImportError, match="macros are not supported"):
        read_input_workbook(buffer.getvalue(), registry, filename="template.xlsx")

    with pytest.raises(WorkbookImportError, match="not a valid .xlsx workbook"):
        read_input_workbook(b"not a zip file", registry, filename="bad.xlsx")

    with pytest.raises(WorkbookImportError, match="larger than the 5 MB"):
        read_input_workbook(b"x" * (MAX_IMPORT_BYTES + 1), registry, filename="big.xlsx")


def test_import_rejects_unknown_duplicate_missing_and_changed_units(
    registry: Registry,
) -> None:
    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    row = row_for(sheet, "grid_connection_cost_rm_per_wp")
    sheet.cell(row=row, column=1, value="not_a_parameter")
    with pytest.raises(WorkbookImportError) as exc_info:
        read_input_workbook(to_bytes(workbook), registry, filename="unknown.xlsx")
    message = str(exc_info.value)
    assert "unknown Parameter ID 'not_a_parameter'" in message
    assert "Missing parameter: grid_connection_cost_rm_per_wp" in message

    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    sheet.cell(
        row=row_for(sheet, "grid_connection_cost_rm_per_wp"),
        column=1,
        value="epc_cost_rm_per_wp",
    )
    with pytest.raises(WorkbookImportError, match="duplicate Parameter ID"):
        read_input_workbook(to_bytes(workbook), registry, filename="duplicate.xlsx")

    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    sheet.cell(row=row_for(sheet, "ppa_tariff_rm_per_kwh"), column=4, value="RM/MWh")
    with pytest.raises(WorkbookImportError, match="unit must remain 'RM/kWh'"):
        read_input_workbook(to_bytes(workbook), registry, filename="unit.xlsx")


def test_import_rejects_invalid_values_and_cross_field_errors(
    registry: Registry,
) -> None:
    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    gearing_row = row_for(sheet, "gearing_pct")
    sheet.cell(row=gearing_row, column=5, value=95.0)
    with pytest.raises(WorkbookImportError) as exc_info:
        read_input_workbook(to_bytes(workbook), registry, filename="range.xlsx")
    assert f"Row {gearing_row} (gearing_pct): must be between" in str(exc_info.value)

    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    sheet.cell(row=row_for(sheet, "ppa_term_years"), column=5, value=15)
    with pytest.raises(WorkbookImportError) as exc_info:
        read_input_workbook(to_bytes(workbook), registry, filename="cross.xlsx")
    assert "debt_tenor_years" in str(exc_info.value)
    assert "must not exceed ppa_term_years" in str(exc_info.value)

    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    sheet.cell(row=row_for(sheet, "ppa_term_years"), column=5, value=21.5)
    with pytest.raises(WorkbookImportError, match="must be a whole number"):
        read_input_workbook(to_bytes(workbook), registry, filename="fraction.xlsx")

    workbook = open_template(registry)
    sheet = workbook["Inputs"]
    sheet.cell(row=row_for(sheet, "ppa_tariff_rm_per_kwh"), column=5, value="cheap")
    with pytest.raises(WorkbookImportError, match="must be a finite number"):
        read_input_workbook(to_bytes(workbook), registry, filename="text.xlsx")


def test_import_reads_only_the_inputs_sheet(registry: Registry) -> None:
    workbook = open_template(registry)
    extra = workbook.create_sheet("Results")
    extra["A1"] = "=1+1"
    extra["A2"] = "ignored"
    workbook["Inputs"].cell(
        row=row_for(workbook["Inputs"], "ppa_tariff_rm_per_kwh"),
        column=5,
        value=0.17,
    )

    imported = read_input_workbook(to_bytes(workbook), registry, filename="extra.xlsx")

    assert imported["ppa_tariff_rm_per_kwh"] == pytest.approx(0.17)


def test_diff_values_works_even_when_current_inputs_are_invalid(
    registry: Registry,
) -> None:
    invalid_current = {**registry.defaults, "gearing_pct": 95.0}
    imported = {**registry.defaults, "gearing_pct": 70.0}

    changes = diff_values(invalid_current, imported, registry)

    assert len(changes) == 1
    assert changes[0].parameter_id == "gearing_pct"
    assert changes[0].current == 95.0
    assert changes[0].imported == 70.0
