"""Import assumptions from an Excel template.

Only the ``Inputs`` sheet is read. Parameter IDs, units, schema version and
value ranges are validated against the registry; formulas, macros and unknown
parameters are rejected. Values returned by ``read_input_workbook`` can be
applied by the caller; this module never edits the running app's state.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from io import BytesIO
from typing import Any
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from solar_calc.assumptions import (
    SCHEMA_VERSION,
    AssumptionValidationError,
    Registry,
    Value,
    validate_values,
)

INPUT_SHEET = "Inputs"
MAX_IMPORT_BYTES = 5 * 1024 * 1024

_REQUIRED_COLUMNS = ("parameter id", "unit", "value")


class WorkbookImportError(ValueError):
    """Raised when an uploaded workbook violates the import contract."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class AssumptionChange:
    parameter_id: str
    label: str
    unit: str
    current: Any
    imported: Value


def _normalise(value: Any) -> str:
    return str(value).strip().lower() if value is not None else ""


def _cell(row: list[Any], index: int) -> Any:
    return row[index] if index < len(row) else None


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def build_input_template(
    current_values: Mapping[str, Any],
    registry: Registry,
) -> bytes:
    """Build an import template pre-filled with the current base inputs."""
    base = validate_values(current_values, registry)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = INPUT_SHEET

    title_font = Font(bold=True, size=14, color="1F4E78")
    note_font = Font(italic=True, size=9, color="595959")
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E78")
    input_fill = PatternFill("solid", fgColor="FFF2CC")
    wrap_top = Alignment(wrap_text=True, vertical="top")

    sheet["A1"] = "Malaysia Solar Investment Calculator - assumption import template"
    sheet["A1"].font = title_font
    sheet["A2"] = (
        "Edit only the Value column (yellow). Do not change Parameter ID, Unit "
        "or Schema version. Save as .xlsx. Formulas and macros are not accepted."
    )
    sheet["A2"].font = note_font
    sheet["A2"].alignment = wrap_top
    sheet.merge_cells("A2:H2")
    sheet.row_dimensions[2].height = 30

    sheet["A4"] = "Schema version"
    sheet["B4"] = registry.schema_version
    sheet["A5"] = "Registry reviewed"
    sheet["B5"] = registry.reviewed
    sheet["A6"] = "How to import"
    sheet["B6"] = (
        "Download, edit the yellow Value cells, save, then upload the file in "
        "the app's Import assumptions from Excel panel."
    )
    sheet["B6"].alignment = wrap_top
    sheet.merge_cells("B6:H6")
    sheet.row_dimensions[6].height = 30

    headers = [
        "Parameter ID",
        "Category",
        "Parameter",
        "Unit",
        "Value",
        "Min",
        "Max",
        "Note",
    ]
    header_row = 8
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=column, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )

    for offset, parameter in enumerate(registry.parameters, start=1):
        row = header_row + offset
        sheet.cell(row=row, column=1, value=parameter.id)
        sheet.cell(row=row, column=2, value=parameter.category)
        sheet.cell(row=row, column=3, value=parameter.label)
        sheet.cell(row=row, column=4, value=parameter.unit)
        value_cell = sheet.cell(row=row, column=5, value=base[parameter.id])
        value_cell.fill = input_fill
        sheet.cell(row=row, column=6, value=parameter.min)
        sheet.cell(row=row, column=7, value=parameter.max)
        note_cell = sheet.cell(row=row, column=8, value=parameter.note)
        note_cell.alignment = wrap_top
        sheet.row_dimensions[row].height = 30

    sheet.freeze_panes = f"A{header_row + 1}"
    widths = {
        "A": 36,
        "B": 12,
        "C": 42,
        "D": 28,
        "E": 14,
        "F": 12,
        "G": 12,
        "H": 70,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    workbook.properties.title = (
        "Malaysia Solar Investment Calculator - assumption import template"
    )
    workbook.properties.creator = "Malaysia Solar Investment Calculator"

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _check_container(data: bytes, filename: str | None) -> None:
    errors: list[str] = []
    if filename is not None and not filename.lower().endswith(".xlsx"):
        errors.append("Only .xlsx files are accepted; macros and .xlsm are not supported.")
    if len(data) > MAX_IMPORT_BYTES:
        errors.append("Workbook is larger than the 5 MB import limit.")
    if not data:
        errors.append("The uploaded file is empty.")
    if errors:
        raise WorkbookImportError(errors)

    try:
        with ZipFile(BytesIO(data)) as archive:
            names = {name.lower() for name in archive.namelist()}
    except BadZipFile as exc:
        raise WorkbookImportError(["The uploaded file is not a valid .xlsx workbook."]) from exc
    if any(name.endswith("vbaproject.bin") for name in names):
        raise WorkbookImportError(["Workbooks containing macros are not supported."])


def _find_schema_version(rows: list[list[Any]], header_row: int) -> Any:
    for row in rows[: header_row - 1]:
        if row and _normalise(_cell(row, 0)) == "schema version":
            return _cell(row, 1)
    return None


def read_input_workbook(
    data: bytes,
    registry: Registry,
    filename: str | None = None,
) -> dict[str, Value]:
    """Read and validate an import workbook, returning canonical values.

    Raises ``WorkbookImportError`` with a list of user-facing errors when the
    workbook is invalid. No partial result is returned.
    """
    _check_container(data, filename)

    try:
        workbook = load_workbook(
            BytesIO(data), read_only=True, data_only=False
        )
    except Exception as exc:
        raise WorkbookImportError(
            [f"Could not read the workbook: {exc}"]
        ) from exc

    try:
        if INPUT_SHEET not in workbook.sheetnames:
            raise WorkbookImportError(
                [f"Workbook must contain an {INPUT_SHEET!r} sheet."]
            )
        sheet = workbook[INPUT_SHEET]
        rows: list[list[Any]] = []
        formula_errors: list[str] = []
        for row_number, cells in enumerate(sheet.iter_rows(), start=1):
            values: list[Any] = []
            for cell in cells:
                value = cell.value
                is_formula = getattr(cell, "data_type", None) == "f" or (
                    isinstance(value, str) and value.lstrip().startswith("=")
                )
                if is_formula:
                    formula_errors.append(
                        f"Cell {cell.coordinate}: formulas are not allowed; enter values only."
                    )
                values.append(value)
            rows.append(values)
    finally:
        workbook.close()

    if formula_errors:
        raise WorkbookImportError(formula_errors)

    header_row = 0
    columns: dict[str, int] = {}
    for row_number, row in enumerate(rows, start=1):
        labels = [_normalise(value) for value in row]
        if all(column in labels for column in _REQUIRED_COLUMNS):
            header_row = row_number
            columns = {column: labels.index(column) for column in _REQUIRED_COLUMNS}
            break
    if header_row == 0:
        raise WorkbookImportError(
            [
                "Inputs sheet must contain the columns Parameter ID, Unit and Value."
            ]
        )

    errors: list[str] = []
    raw_schema = _find_schema_version(rows, header_row)
    if raw_schema is None:
        errors.append("Schema version is missing from the Inputs sheet.")
    elif str(raw_schema).strip() != SCHEMA_VERSION:
        errors.append(
            f"Template schema version {raw_schema!r} does not match the required "
            f"schema {SCHEMA_VERSION!r}; download a new template."
        )

    by_id = registry.by_id
    collected: dict[str, Any] = {}
    row_by_id: dict[str, int] = {}
    id_col = columns["parameter id"]
    unit_col = columns["unit"]
    value_col = columns["value"]

    for row_number in range(header_row + 1, len(rows) + 1):
        row = rows[row_number - 1]
        parameter_id = _cell(row, id_col)
        value = _cell(row, value_col)
        if _is_blank(parameter_id) and _is_blank(value):
            continue
        if _is_blank(parameter_id):
            errors.append(f"Row {row_number}: Parameter ID is missing.")
            continue
        if not isinstance(parameter_id, str):
            errors.append(
                f"Row {row_number}: Parameter ID must be text, got {parameter_id!r}."
            )
            continue
        parameter_id = parameter_id.strip()
        if parameter_id not in by_id:
            errors.append(f"Row {row_number}: unknown Parameter ID {parameter_id!r}.")
            continue
        if parameter_id in collected:
            errors.append(
                f"Row {row_number}: duplicate Parameter ID {parameter_id!r} "
                f"(first seen on row {row_by_id[parameter_id]})."
            )
            continue

        parameter = by_id[parameter_id]
        unit = _cell(row, unit_col)
        if _normalise(unit) != _normalise(parameter.unit):
            errors.append(
                f"Row {row_number} ({parameter_id}): unit must remain "
                f"{parameter.unit!r}, got {unit!r}."
            )
            continue

        collected[parameter_id] = value
        row_by_id[parameter_id] = row_number

    for parameter_id in registry.by_id:
        if parameter_id not in collected:
            errors.append(f"Missing parameter: {parameter_id}.")

    if errors:
        raise WorkbookImportError(errors)

    try:
        return validate_values(collected, registry)
    except AssumptionValidationError as exc:
        annotated: list[str] = []
        for error in exc.errors:
            parameter_id, _, message = error.partition(":")
            row_number = row_by_id.get(parameter_id)
            prefix = f"Row {row_number} ({parameter_id})" if row_number else parameter_id
            annotated.append(f"{prefix}: {message.strip() or error}")
        raise WorkbookImportError(annotated) from exc


def diff_values(
    current_values: Mapping[str, Any],
    imported_values: Mapping[str, Value],
    registry: Registry,
) -> tuple[AssumptionChange, ...]:
    """Return parameters whose current and imported values differ."""
    changes: list[AssumptionChange] = []
    for parameter in registry.parameters:
        current = current_values.get(parameter.id)
        imported = imported_values[parameter.id]
        if current != imported:
            changes.append(
                AssumptionChange(
                    parameter_id=parameter.id,
                    label=parameter.label,
                    unit=parameter.unit,
                    current=current,
                    imported=imported,
                )
            )
    return tuple(changes)
