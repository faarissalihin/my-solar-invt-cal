"""Rebuild the synthetic example workbook from the reviewed defaults."""

from pathlib import Path

from solar_calc.assumptions import load_registry
from solar_calc.excel_export import build_excel_report
from solar_calc.scenarios import SCENARIOS_BY_ID

registry = load_registry()
output_path = Path(__file__).resolve().parent / "base_case.xlsx"
output_path.write_bytes(
    build_excel_report(
        registry.defaults,
        registry,
        SCENARIOS_BY_ID["base"],
        metric="project_npv",
    )
)
print(f"Wrote {output_path}")
