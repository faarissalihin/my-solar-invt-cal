# Changelog

All notable changes to this project are documented here.

## [0.2.3] - 2026-12-29

### Changed

- Import template now includes an **Instructions** sheet listing the editing rules, validation limits and post-import behaviour. The Inputs sheet points to it and the importer still reads only Inputs.

## [0.2.2] - 2026-12-29

### Changed

- Removed the diagnostic `Summary!D4` report-format marker from the Excel export; the app footer still shows the version.

## [0.2.1] - 2026-12-29

### Changed

- Excel report formatting: disable wrap text on Summary `A2`, `B5`, `B6`, `A42`–`A45` and Assumptions `A2`; regenerated `examples/base_case.xlsx`.
- Excel Summary `D4` now records the report format version, and the app footer shows the app version, so a stale deployment can be identified from the downloaded file.

## [0.2.0] - 2026-12-29

### Added

- Excel assumption import: download a template pre-filled with current base inputs, edit the Value column, upload it, preview differences and apply atomically.
- Import validation: schema version, parameter IDs, units, value ranges, cross-field rules, formulas, macros and file size.
- `requirements.txt` with pinned runtime dependencies for Streamlit Community Cloud.
- `docs/deployment.md` with deployment steps, post-deploy checks, update behaviour and troubleshooting.
- Hosted public demo at <https://my-solar-invt-cal.streamlit.app/>.

## [0.1.0] - 2026-12-29

### Added

- Pre-tax cash-flow engine for a single grid-connected solar farm under a flat-tariff PPA: energy, CAPEX, OPEX, maintenance reserve, debt schedule, project and equity cash flows.
- Metrics: project NPV, project IRR, equity IRR, LCOE, equity multiple, project/equity payback, DSCR, and breakeven tariffs.
- Deterministic sensitivity: tornado, two-way tables (tariff × CAPEX, tariff × yield) and Base/Conservative/Optimistic scenarios.
- Streamlit app with all 22 parameters, scenario selector, Summary, Cash flow, Sensitivity and Method & sources tabs, plus Reset to defaults.
- Excel report export with Summary, Assumptions, Cash Flow, Debt Schedule and Sensitivity sheets. The workbook contains values, not formulas.
- Reviewed default assumptions with per-parameter sources and a full reference list in `docs/sources.md`.
- Synthetic example workbook at `examples/base_case.xlsx`.
- Test suite covering assumptions, engine identities, sensitivity, scenarios, Streamlit app and Excel reconciliation.
- GitHub Actions test workflow for Python 3.11 and 3.12.

### Known limits

- Pre-tax only; tax, incentives and capital allowances are excluded.
- No post-PPA revenue, residual value, merchant sales, battery storage or C&I/rooftop NEM.
- Defaults are an illustrative 30 MWp example; several inputs are author planning assumptions, not market data.
- Excel import of assumptions is deferred to a future release.

[0.2.3]: https://github.com/faarissalihin/my-solar-invt-cal/releases/tag/v0.2.3
[0.2.2]: https://github.com/faarissalihin/my-solar-invt-cal/releases/tag/v0.2.2
[0.2.1]: https://github.com/faarissalihin/my-solar-invt-cal/releases/tag/v0.2.1
[0.2.0]: https://github.com/faarissalihin/my-solar-invt-cal/releases/tag/v0.2.0
[0.1.0]: https://github.com/faarissalihin/my-solar-invt-cal/releases/tag/v0.1.0
