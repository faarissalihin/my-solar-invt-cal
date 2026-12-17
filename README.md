# Malaysia Solar Investment Calculator

A transparent pre-feasibility tool for a grid-connected solar farm in Malaysia selling electricity under a power purchase agreement (PPA).

> **Status: Phase 0 — model contract.** The calculation engine, Streamlit app and Excel export are not built yet. This repository currently defines the parameter set, modelling conventions and project skeleton.

## Purpose

Estimate whether a proposed solar farm can support a viable investment by projecting:

- annual electricity generation;
- project cost and operating cost;
- revenue under a flat PPA tariff;
- pre-tax project and equity returns;
- sensitivity to electricity price and other key assumptions.

Python will be the single calculation engine. Streamlit will provide the interactive browser UI, and Excel will be a generated report, not a second model.

## Scope

One grid-connected solar farm, annual resolution, evaluation horizon equal to the PPA term, nominal pre-tax cash flows. Debt is modelled with a fixed-rate annuity; major equipment replacement is included.

Excluded: C&I rooftop/NEM, batteries, merchant revenue, post-PPA revenue, residual value, tax and incentives, working capital, Monte Carlo and hourly/GIS simulation.

Read [docs/methodology.md](docs/methodology.md) for definitions and formulas. The [parameter registry](data/defaults.toml) holds stable parameter IDs, units, ranges and provisional defaults.

## Planned deliverables

- [x] Phase 0 — repository skeleton, parameter contract, modelling conventions
- [ ] Phase 1 — calculation engine and tests
- [ ] Phase 2 — Streamlit app
- [ ] Phase 3 — Excel report export, documentation and public `v0.1.0`

The Excel assumption import is a future enhancement, not part of `v0.1.0`.

## Development

Python 3.11 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The Phase 0 contract has no runtime dependencies.

## Disclaimer

This is a screening tool and not investment, tax, legal or engineering advice. It is not a bankable financial model.

## License

MIT — see [LICENSE](LICENSE).
