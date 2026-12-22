# Malaysia Solar Investment Calculator

[![tests](https://github.com/faarissalihin/my-solar-invt-cal/actions/workflows/tests.yml/badge.svg)](https://github.com/faarissalihin/my-solar-invt-cal/actions/workflows/tests.yml)

A transparent pre-feasibility tool for a grid-connected solar farm in Malaysia selling electricity under a power purchase agreement (PPA).

> **Status: Phase 2 in progress — full input sidebar.** The Python engine, sensitivity analysis and scenarios are implemented and tested. The Streamlit sidebar now exposes all 22 parameters; tabbed results, charts, sensitivity UI and Excel export are not built yet.

## Purpose

Estimate whether a proposed solar farm can support a viable investment by projecting:

- annual electricity generation;
- project cost and operating cost;
- revenue under a flat PPA tariff;
- pre-tax project and equity returns;
- sensitivity to electricity price and other key assumptions.

Python will be the single calculation engine. Streamlit will provide the interactive browser UI, and Excel will be a generated report, not a second model.

## Scope

One grid-connected solar farm, annual resolution, evaluation horizon equal to the PPA term, nominal pre-tax cash flows. Debt is modelled with a fixed-rate annuity; major equipment replacement is pre-funded through a notional maintenance reserve.

Excluded: C&I rooftop/NEM, batteries, merchant revenue, post-PPA revenue, residual value, tax and incentives, working capital, Monte Carlo and hourly/GIS simulation.

Read [docs/methodology.md](docs/methodology.md) for definitions and formulas. The [parameter registry](data/defaults.toml) holds stable parameter IDs, units, ranges and provisional defaults.

## Planned deliverables

- [x] Phase 0 — repository skeleton, parameter contract, modelling conventions
- [x] Phase 1 — calculation engine, sensitivity, scenarios and tests
- [ ] Phase 2 — Streamlit app (in progress: full input sidebar only)
- [ ] Phase 3 — Excel report export, documentation and public `v0.1.0`

The Excel assumption import is a future enhancement, not part of `v0.1.0`.

## Run the app

```bash
streamlit run app.py
```

Streamlit opens the app in the default browser, usually at `http://localhost:8501`. The sidebar contains all 22 parameters, grouped by category, with fixed units and valid ranges, plus a reset button. The main area currently shows six headline metrics, breakeven tariffs and a preview of the first five operating years. The tabbed interface, charts and sensitivity UI are still to come.

## Engine

The engine has no runtime dependencies beyond the standard library; only the Streamlit app depends on Streamlit.

```python
from solar_calc.assumptions import load_registry
from solar_calc.engine import run_model

registry = load_registry()
result = run_model(registry.defaults, registry)
print(result.metrics)
```

It returns capital costs, annual cash-flow and debt-schedule rows, project and equity IRRs, NPV, LCOE, DSCR, payback, equity multiple and breakeven tariffs. `solar_calc.sensitivity` provides tornado and two-way tables; `solar_calc.scenarios` provides the Base, Conservative and Optimistic overlays.

## Development

Python 3.11 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The engine has no runtime dependencies outside the Python standard library.

## Disclaimer

This is a screening tool and not investment, tax, legal or engineering advice. It is not a bankable financial model.

## License

MIT — see [LICENSE](LICENSE).
