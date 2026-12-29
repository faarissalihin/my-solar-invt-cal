# Methodology

> **Status: v0.2.0 (Phase 5).** The engine in [`solar_calc/`](../solar_calc/), the Streamlit app, the Excel report export and the Excel assumption import implement these rules. Parameter IDs refer to [`data/defaults.toml`](../data/defaults.toml). The registry is the source of truth for units, ranges and defaults; this document is the source of truth for how those parameters are used. References and planning-assumption notes are in [`docs/sources.md`](sources.md).

## 1. Scope

The model screens a single grid-connected solar farm selling all output under a flat-tariff PPA in Malaysia. It is a pre-feasibility tool, not a bankable model. The following are deliberately excluded: tax and incentives, post-PPA revenue, residual or terminal value, working capital, debt service reserves, default mechanics, refinancing, merchant sales, carbon or REC revenue, and hourly or location-based energy simulation.

## 2. Conventions

- Currency is Malaysian ringgit (RM). Energy is in MWh; capacity is DC capacity in MWp.
- Construction is collapsed into year 0 (`t = 0`). Operating years are `t = 1 .. N`, where `N = ppa_term_years`. There is no separate construction cash-flow schedule.
- All investment, including the estimated financing fees and interest during construction (IDC), occurs at `t = 0`. Debt is drawn at `t = 0`; repayment starts in operating year 1.
- Cash flows occur at the end of each operating year and are discounted from `t = 0`. Year-0 cash flows are not discounted.
- Cash flows are nominal. The PPA tariff is flat and not escalated. OPEX and replacement costs escalate annually by `opex_inflation_pct_per_year`. `discount_rate_pct` is therefore a nominal rate.
- Percentage parameters are stored in percentage points: `5.0` means 5% and is divided by 100 in formulas.
- The model is pre-tax. No corporate tax, capital allowances or tax incentives are calculated.
- Values are carried at full precision; rounding is for display only.

## 3. Parameter contract

`data/defaults.toml` defines every input with a stable `id`, category, label, unit, type, allowed range, reviewed default and source metadata. `load_registry` rejects a malformed registry. `validate_values` checks completeness, types, finiteness, ranges and cross-field rules before any calculation.

Every parameter also records a `source` and, where one exists, a `source_url`. Parameters without a URL are author planning assumptions, not market data.

Cross-field rule in schema 0.2:

- `debt_tenor_years` must not exceed `ppa_term_years`.

Schema 0.2 defaults are a reviewed illustrative example (reviewed 2026-12-29), not project-specific advice. See [docs/sources.md](sources.md) for the references, conversions and planning assumptions.

## 4. Generation and revenue

Let:

- `C` = `capacity_mwp` (MWp)
- `Y` = `specific_yield_kwh_per_kwp_year` (kWh/kWp/year)
- `d` = `degradation_rate_pct_per_year` / 100
- `N` = `ppa_term_years`
- `p` = `ppa_tariff_rm_per_kwh` (RM/kWh)

Energy in operating year `t`:

```text
E_t (MWh) = C × Y × (1 − d)^(t − 1)
```

Year 1 uses the undegraded specific yield. Each later year compounds the degradation loss. `Y` is the net yield at the meter and already includes performance ratio, system losses, availability and DC/AC clipping; none of those are deducted again.

Revenue:

```text
Revenue_t (RM) = E_t × 1,000 × p
```

`1,000` converts MWh to kWh. There is no tariff escalation, curtailment volume or merchant revenue.

## 5. Capital cost

The three unit-cost parameters are in RM per Wp of DC capacity. Converting MWp to Wp multiplies by 1,000,000:

```text
base_capex           = (epc_cost_rm_per_wp + grid_connection_cost_rm_per_wp
                        + development_cost_rm_per_wp) × C × 1,000,000

contingency          = contingency_pct / 100 × base_capex
capex_before_finance = base_capex + contingency
```

Financing fees and IDC depend on debt, while gearing is a share of total project cost, which includes those fees. With `g = gearing_pct / 100` and `f = financing_cost_pct / 100`, the two are solved together in one step:

```text
financing_cost     = f × debt
debt               = g × (capex_before_finance + financing_cost)
                   = g × capex_before_finance / (1 − g × f)

total_project_cost = capex_before_finance + financing_cost
equity             = total_project_cost − debt
```

The denominator is always positive within the allowed ranges (`g ≤ 0.90`, `f ≤ 0.15`). With zero gearing, debt and financing cost are zero. Gearing remains exactly `debt / total_project_cost`.

`financing_cost` is an upfront estimate of arrangement fees and IDC. It is included in total project cost and therefore in project cash flows, debt sizing and LCOE. Interest on drawn debt is not part of project cash flows; it is paid from CFADS in the financing schedule.

## 6. Operating cost, replacements and the maintenance reserve

Let `i = opex_inflation_pct_per_year / 100` and `I = replacement_interval_years`.

Year-1 base OPEX:

```text
base_opex = C × (om_cost_rm_per_mwp_year + land_and_admin_cost_rm_per_mwp_year)
            + insurance_pct_of_project_cost_per_year / 100 × total_project_cost
```

OPEX in operating year `t`:

```text
OPEX_t = base_opex × (1 + i)^(t − 1)
```

Insurance is charged on initial total project cost and escalated like the other OPEX lines.

A physical replacement (for example, inverters) occurs at every operating year `r` that is a multiple of `I` and lies within the horizon:

```text
Replacement_r = C × replacement_cost_rm_per_mwp × (1 + i)^(r − 1)
```

and `Replacement_t = 0` in other years.

To avoid a one-year liquidity cliff, each replacement is pre-funded through a notional major-maintenance reserve account. For the event at year `r`, the reserve cycle is years `r − I + 1` through `r` and the annual contribution is:

```text
ReserveContribution_t = Replacement_r / I     for t = r − I + 1 .. r
```

Cycles do not overlap because events occur every `I` years. A replacement falling after year `N` is outside the horizon and raises no reserve. Setting `replacement_cost_rm_per_mwp` to zero disables both the cost and the contributions. The reserve earns no interest:

```text
ReserveBalance_0 = 0
ReserveBalance_t = ReserveBalance_(t−1) + ReserveContribution_t − Replacement_t
```

The balance returns to zero at each replacement event. Reserve contributions are an internal cash transfer, not an extra project cost. Physical replacement capex still enters project cash flow and LCOE in the year it is incurred.

## 7. Financing

Let:

- `r` = `interest_rate_pct_per_year` / 100
- `T` = `debt_tenor_years`

Debt and equity are determined in section 5. Debt is repaid in `T` equal annual instalments starting in operating year 1, with no grace period:

```text
A = debt × r / (1 − (1 + r)^(−T))        if r > 0
A = debt / T                             if r = 0
```

For each year `t = 1 .. T`:

```text
interest_t  = r × opening_balance_t
principal_t = A − interest_t
closing_balance_t = opening_balance_t − principal_t
```

The final instalment is adjusted so the closing balance is zero within floating-point tolerance. After year `T`, debt service is zero. If gearing is zero, debt, debt service and DSCR are not applicable.

Cash flow available for debt service is measured after funding the maintenance reserve, not after the lumpy replacement capex (which the reserve pays):

```text
CFADS_t = Revenue_t − OPEX_t − ReserveContribution_t

DSCR_t = CFADS_t / A        for t = 1 .. T
```

Minimum and average DSCR are calculated over the years with debt service. DSCR below 1.0 means CFADS does not cover scheduled service. DSCR below `dscr_covenant_x` triggers a display warning only: the model does not create a debt service reserve, accelerate debt or declare default. Any shortfall is funded by additional equity in that year's equity cash flow.

## 8. Cash flows

Project cash flow shows physical replacement capex when incurred and excludes the internal reserve transfer:

```text
ProjectFCF_0 = −total_project_cost
ProjectFCF_t = Revenue_t − OPEX_t − Replacement_t
             = CFADS_t + ReserveContribution_t − Replacement_t     for t = 1 .. N
```

Equity cash flow is after reserve funding and debt service:

```text
EquityFCF_0 = −equity
EquityFCF_t = CFADS_t − A                for t = 1 .. T
EquityFCF_t = CFADS_t                    for t = T + 1 .. N
```

The two views reconcile every year:

```text
ProjectFCF_t = EquityFCF_t + DebtService_t + (ReserveBalance_t − ReserveBalance_(t−1))
```

A negative equity cash flow in an operating year is an additional equity contribution. The model has no cash balance, debt service reserve or default state.

## 9. Metrics

Let `rd = discount_rate_pct / 100`.

**Net present value (project):**

```text
NPV = −total_project_cost
      + Σ(t = 1 .. N) ProjectFCF_t / (1 + rd)^t
```

`ProjectFCF_t` is revenue minus OPEX minus actual replacement capex when incurred (section 8); the internal reserve transfer cancels out at the project level.

**Project IRR:** the rate at which the project cash flows have zero NPV. It is pre-tax and does not include interest or principal, but it does include the financing fee and IDC estimate in year 0.

**Equity IRR:** the rate at which the equity cash flows (`t = 0 .. N`) have zero NPV.

If a cash-flow series changes sign more than once, or has no real root, IRR is reported as not available rather than selecting an arbitrary root.

**LCOE:**

```text
LCOE (RM/kWh) = [ total_project_cost
                  + Σ(t = 1 .. N) (OPEX_t + Replacement_t) / (1 + rd)^t ]
                / [ Σ(t = 1 .. N) E_t × 1,000 / (1 + rd)^t ]
```

Discounted, pre-tax project LCOE at `rd`. It includes the financing fee and IDC estimate and excludes interest and debt repayment. It can be compared directly with the flat PPA tariff. Because of the model's simplifications, the flat tariff that makes project NPV zero equals this discounted LCOE.

**Equity multiple:**

```text
Σ positive EquityFCF_t / |Σ negative EquityFCF_t|,   t = 0 .. N
```

Total equity distributions divided by total equity contributed, including any later shortfall funding. It complements IRR and is the model's explicit return-on-equity measure; no separate ambiguous "ROI" figure is reported.

**Payback:** for project and equity cash flows separately, the first operating year in which cumulative cash flow becomes non-negative, interpolated linearly within that year:

```text
payback = (t − 1) + (−cumulative_{t − 1}) / cash_flow_t
```

If cumulative cash flow never becomes non-negative within the horizon, payback is reported as not reached.

**DSCR:** minimum and average as defined in section 7, plus the annual series.

**Breakeven tariff:** the flat `p` that makes project NPV equal to zero at `rd`, and the flat `p` that makes equity IRR equal to `equity_hurdle_rate_pct`. All other assumptions are held constant. The engine searches non-negative tariffs numerically and reports not available if no solution is found. Project NPV is linear in `p`, so its breakeven tariff is unique when energy output is positive.

## 10. Sensitivity and scenarios

The sensitivity module reuses the same engine:

| Shock | Parameters changed | Low / high |
|---|---|---|
| Tariff | `ppa_tariff_rm_per_kwh` | −30% / +30% |
| CAPEX | EPC, grid connection and development unit costs | −20% / +20% |
| Specific yield | `specific_yield_kwh_per_kwp_year` | −10% / +10% |
| OPEX | Fixed O&M, land/admin and insurance | −20% / +20% |
| Interest rate | `interest_rate_pct_per_year` | −2.0 / +2.0 percentage points |

- One-way tornado on these five shocks, ranked by swing in the selected metric.
- Two-way tables for tariff × CAPEX and tariff × yield, with five points per axis expressed as percentage changes from base (including 0%).
- The two breakeven tariffs defined in section 9.

Sensitivity outcomes are clipped to the parameter ranges in the registry. Sensitivity ranges are implementation settings, not model parameters, and the UI will display the cases used.

Named scenarios are overlays on the base inputs:

| Scenario | Tariff | CAPEX | Yield | OPEX | Interest rate |
|---|---|---|---|---|---|
| Base | 0% | 0% | 0% | 0% | 0 pp |
| Conservative | −10% | +10% | −10% | +10% | +1.5 pp |
| Optimistic | +10% | −10% | +10% | −10% | −1.5 pp |

Scenario overlays use the same shock definitions as the tornado.

## 11. Exclusions and simplifications

- No tax, capital allowances or incentives. Returns are pre-tax.
- No post-PPA revenue, residual value or decommissioning cost. Project life equals the PPA term.
- No merchant price forecast, curtailment volume or tariff escalation.
- No construction-period schedule: all capital is spent at `t = 0`; financing fees and IDC are a percentage estimate.
- No debt service reserve, cash sweep, refinancing, grace period or default mechanics. Debt service shortfalls are funded by equity. The major-maintenance reserve earns no interest and only funds scheduled replacements inside the horizon.
- No working capital, inflation on the tariff, foreign-exchange effects or carbon/REC revenue.
- Specific yield is a user input. The model does not simulate weather, hourly dispatch, shading, GIS or P50/P90 uncertainty.
- No Monte Carlo simulation; sensitivity is deterministic scenario analysis.

## 12. Governance and Excel exchange

- Parameter IDs, units and meanings are stable. A change of meaning requires a new ID and a schema version bump.
- Defaults carry `status = "reviewed"` and a review date. Every parameter must state a source; parameters with no public benchmark are labelled as planning assumptions and have no `source_url`.
- `solar_calc.excel_export` produces a value-only snapshot workbook with Summary, Assumptions, Cash Flow, Debt Schedule and Sensitivity sheets. It is a report, not a second calculation model.
- `solar_calc.excel_import` builds an `Inputs` template pre-filled with the current base inputs and reads an edited workbook back. Rows are matched by Parameter ID, and the workbook must carry the current schema version and unchanged units. The imported values pass through the same validation as UI inputs before a preview is shown.
- Import is all-or-nothing. Formulas, macros, unknown or duplicate IDs and files above 5 MB are rejected. The caller applies returned values only after user confirmation; imported values then populate the same base inputs and reset the scenario to Base. Excel remains an input container; no financial formula in a workbook is evaluated by the system.
