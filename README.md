# Malaysia Solar Investment Calculator

[![tests](https://github.com/faarissalihin/my-solar-invt-cal/actions/workflows/tests.yml/badge.svg)](https://github.com/faarissalihin/my-solar-invt-cal/actions/workflows/tests.yml)

A transparent pre-feasibility tool for a grid-connected solar farm in Malaysia selling electricity under a power purchase agreement (PPA).

**Live demo:** <https://my-solar-invt-cal.streamlit.app/>

> **Status: v0.2.3 — Phase 5 complete; hosted demo live.** The Python engine, Streamlit app, sensitivity analysis, scenarios, Excel report export and Excel assumption import are implemented and tested. Defaults are an illustrative 30 MWp example reviewed on 2026-12-29; sourced benchmarks and author planning assumptions are labelled separately.

## Purpose

Estimate whether a proposed solar farm can support a viable investment by projecting:

- annual electricity generation;
- project cost and operating cost;
- revenue under a flat PPA tariff;
- pre-tax project and equity returns;
- sensitivity to electricity price and other key assumptions.

Python is the single calculation engine. Streamlit provides the interactive browser UI, and Excel is a generated report snapshot, not a second model.

## Scope

One grid-connected solar farm, annual resolution, evaluation horizon equal to the PPA term, nominal pre-tax cash flows. Debt is modelled with a fixed-rate annuity; major equipment replacement is pre-funded through a notional maintenance reserve.

Excluded: C&I rooftop/NEM, batteries, merchant revenue, post-PPA revenue, residual value, tax and incentives, working capital, Monte Carlo and hourly/GIS simulation.

Read [docs/methodology.md](docs/methodology.md) for definitions and formulas, and [docs/sources.md](docs/sources.md) for references and planning-assumption notes. The [parameter registry](data/defaults.toml) holds stable parameter IDs, units, ranges, reviewed defaults and source metadata.

## Limitations and V2 scope

The model is intentionally a **pre-feasibility screening tool**, not a bankable financial model for final financing approval. Its scope is one grid-connected solar farm, annual resolution, a flat-tariff PPA, user-supplied specific yield, pre-tax cash flows, no battery storage, no NEM/C&I rooftop, no merchant revenue, no weather/GIS simulation, no tax or incentives and no Monte Carlo simulation. These boundaries are deliberate and match the original POC plan; the project is complete at `v0.2.3` for that scope.

Two points must always be kept in mind:

- **Returns are pre-tax.** Do not compare them directly with an investor's after-tax return target. Tax and incentives are not modelled in the POC and are planned for V2.
- **Specific yield is a user assumption**, not the result of an independent energy-yield study. An independent P50/P90 energy-yield assessment is planned for V2.

### When further work is needed (V2)

Further development is warranted only if the goal changes from screening to a financing or final investment-approval model. V2 is expected to cover:

- tax and incentives, including capital allowances and their effect on after-tax returns;
- an independent energy-yield basis: hourly/weather-based simulation or an external yield study, P50/P90 uncertainty and, where useful, Monte Carlo analysis;
- detailed PPA terms and post-PPA assumptions;
- a fuller financing structure: debt service reserve, covenants, cash waterfall, refinancing and other lender requirements;
- any wider asset scope agreed for V2, such as battery storage, C&I/rooftop NEM or merchant revenue, if those become relevant.

None of these are part of the POC or `v0.2.3`; they will be developed in V2 when the project moves toward a bankable financing model. Until then, use this tool for early screening only and verify inputs, tax treatment and energy yield independently before any investment decision.

## Roadmap

- [x] Phase 0 — repository skeleton, parameter contract, modelling conventions
- [x] Phase 1 — calculation engine, sensitivity, scenarios and tests
- [x] Phase 2 — Streamlit app with scenarios, cash-flow charts and sensitivity tabs
- [x] Phase 3 — Excel report export, reviewed defaults and sources, public `v0.1.0`
- [x] Phase 4 — hosted Streamlit demo at <https://my-solar-invt-cal.streamlit.app/>
- [x] Phase 5 — import assumptions from an Excel template; further feedback-driven additions remain open
- [ ] V2 (future, not started) — bankable-model extensions: tax and incentives, P50/P90 energy yield, detailed PPA terms and a fuller financing structure; only if the goal changes to financing approval

## Run the app

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
streamlit run app.py
```

Streamlit opens the app in the default browser, usually at `http://localhost:8501`. The sidebar contains all 22 parameters grouped by category, with fixed units and valid ranges, plus a reset button.

The main area has a Base/Conservative/Optimistic scenario selector and four tabs:

- **Summary** — headline metrics, DSCR warnings and breakeven tariff comparison.
- **Cash flow** — cumulative project/equity cash flow, DSCR against the covenant, and the annual cash-flow table.
- **Sensitivity** — tornado chart, ranked table and two-way tables for tariff × CAPEX and tariff × yield.
- **Method & sources** — active assumptions, registry source metadata, method summary and exclusions.

### Excel report

The **Download Excel report** button creates a snapshot for the active scenario and the selected sensitivity metric. The workbook has five sheets:

1. **Summary** — scenario, key metrics, capital structure and notes.
2. **Assumptions** — every parameter with ID, unit, base value, active value, source URL and note.
3. **Cash Flow** — annual energy, revenue, costs, reserve, CFADS, debt service, DSCR and free cash flow.
4. **Debt Schedule** — opening balance, interest, principal, closing balance, CFADS and DSCR.
5. **Sensitivity** — one-way tornado results and both two-way tables.

The workbook contains values only, not formulas.

A pre-generated example is at [`examples/base_case.xlsx`](examples/base_case.xlsx); see [`examples/README.md`](examples/README.md).

### Import assumptions from Excel

In the sidebar, open **Import assumptions from Excel**:

1. Click **Download import template**. The template is pre-filled with the current base inputs, with the editable Value column highlighted. An **Instructions** sheet in the workbook lists the editing rules, validation limits and post-import behaviour.
2. Edit only the yellow **Value** cells and save the file as `.xlsx`.
3. Upload the edited template, review the list of changes, then click **Apply imported assumptions**.
4. The base sidebar inputs are replaced and the scenario resets to Base. The Python engine remains the only calculation model.

Import reads only the `Inputs` sheet and matches rows by Parameter ID. It rejects a wrong schema version, missing/unknown/duplicate IDs, changed units, out-of-range values, formulas, macros and files over 5 MB. Nothing is applied unless the whole workbook is valid. Excel files are read in memory and are not stored by the app.

## Hosted demo

The public demo runs on Streamlit Community Cloud: **<https://my-solar-invt-cal.streamlit.app/>**. No installation or login is required. Apps without traffic for 12 hours go to sleep; a visitor can wake the app from the sleeping page.

Runtime pins are in [`requirements.txt`](requirements.txt). Deployment details, post-deploy checks and troubleshooting are in [`docs/deployment.md`](docs/deployment.md).

## Data and sources

The default case is synthetic. Public benchmarks (LSS tariffs, capex envelope, specific yield, degradation, replacement interval, debt terms, discount rate and equity hurdle) are cited in [docs/sources.md](docs/sources.md). Parameters without a public benchmark are explicitly recorded as **author planning assumptions** in the registry and the Excel Assumptions sheet. They are not a substitute for project due diligence.

## Example default result

At the reviewed defaults in the Base scenario: total project cost RM53.17 million, first-year energy 40,500 MWh, project NPV −RM2.59 million at an 8% discount rate, project IRR 7.32%, equity IRR 10.85%, LCOE RM0.1666/kWh and minimum DSCR 1.28x. These are outputs of the illustrative inputs, not forecasts.

## Engine

The engine has no runtime dependencies beyond the standard library; the Streamlit app uses Streamlit and the Excel export uses openpyxl.

```python
from solar_calc.assumptions import load_registry
from solar_calc.engine import run_model

registry = load_registry()
result = run_model(registry.defaults, registry)
print(result.metrics)
```

It returns capital costs, annual cash-flow and debt-schedule rows, project and equity IRRs, NPV, LCOE, DSCR, payback, equity multiple and breakeven tariffs. `solar_calc.sensitivity` provides tornado and two-way tables, `solar_calc.scenarios` provides the Base, Conservative and Optimistic overlays, `solar_calc.excel_export` builds the Excel snapshot, and `solar_calc.excel_import` validates a returned input template.

## Development

Python 3.11 or newer is required.

```bash
pip install -e ".[dev]"
pytest
```

## Disclaimer

This is a screening tool and not investment, tax, legal or engineering advice. It is not a bankable financial model. Defaults, benchmarks and outputs are illustrative and must be verified before any investment decision.

## License

MIT — see [LICENSE](LICENSE).
