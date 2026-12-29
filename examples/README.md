# Example report

`base_case.xlsx` is a generated Excel snapshot for the synthetic 30 MWp example in the Base scenario, using Project NPV as the sensitivity metric.

It is **not a real project** and not investment advice. Defaults are reviewed in [`docs/sources.md`](../docs/sources.md); some inputs are author planning assumptions.

Regenerate it from the repository root:

```bash
source .venv/bin/activate
python examples/build_example.py
```

The workbook has five sheets: Summary, Assumptions, Cash Flow, Debt Schedule and Sensitivity. It contains values, not formulas.
