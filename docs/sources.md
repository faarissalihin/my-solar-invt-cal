# Data sources and planning assumptions

**Review date:** 2026-12-29  
**Parameter registry:** [`data/defaults.toml`](../data/defaults.toml), schema 0.2  
**Status:** reviewed illustrative example — not investment advice

The default case is a **synthetic 30 MWp project**, not a real project. Every parameter in the registry records a `source`; parameters with no `source_url` are author planning assumptions. This page explains the references, conversions and limits behind the defaults.

## References

1. **Suruhanjaya Tenaga (Energy Commission).** *Guidelines on Large-Scale Solar PV Plant for Connection to Electricity Network* (PDF, accessed 2026-12-29). Establishes a 21-year SPPA with one fixed energy rate throughout.  
   <https://st.gov.my/sites/default/files/2026-02/Guidelines-on-Large-Scale-Solar-PV-Plant-for-Connection-to-Electricity-Network.pdf>

2. **The Star.** "Undercurrents in solar wave", 27 September 2025. Reports LSS5 and LSS5+ tariff ranges of 13.75–18 sen/kWh (LSS4: 17.68–24.81 sen/kWh), industry project IRRs of 5–7%, and cost pressure from modules and SST.  
   <https://www.thestar.com.my/business/business-news/2025/09/27/undercurrents-in-solar-wave>

3. **The Star.** "Positive outlook for Samaiden on EC selection", 1 January 2025. Reports RHB Research assuming an 8% project IRR and RM2.3 million capex per MW for an LSS5 project, with a 21-year TNB PPA.  
   <https://www.thestar.com.my/business/business-news/2025/01/01/positive-outlook-for-samaiden-on-ec-selection>

4. **ERS Energy.** "Investment & Project Structuring" (accessed 2026-12-29). Indicative Malaysian LSS worked examples: 30 MWp plant, ~15 sen/kWh PPA, ~38 GWh P50, 25/75 equity/debt, ~5.5% p.a. 18-year non-recourse debt, average DSCR at least 1.3x, equity IRR 8.5–12%, and specific yield of 1,200–1,350 kWh/kWp/year in Peninsular Malaysia. These are commercial indicative figures, not an independent benchmark.  
   <https://ers.my/investment-structuring>

5. **Ismail, S., Kusaini, K., Siran, S. and Abdullah, K. (2026).** "Assessing the Impact of Standby Charges on the Financial Viability of Rooftop Solar PV Systems in Malaysia." *International Journal of Integrated Engineering* 18(2), 213–225. A 6.9 MWp Malaysian C&I rooftop case using OPEX of RM30/kWp/year and CAPEX of RM2,450/kWp. Used only as an order-of-magnitude anchor for all-in OPEX; it is not a utility-scale benchmark.  
   <https://doi.org/10.30880/ijie.2026.18.02.017>

6. **Jordan, D.C. and Kurtz, S.R. (2012).** "Photovoltaic Degradation Rates — An Analytical Review." NREL. Reports a median degradation rate of 0.5%/year and a mean of 0.8%/year across published field rates.  
   <https://www.osti.gov/biblio/1045052>

7. **Ilham, Dahlan and Hussin (2026).** "Development of an Optimal Solar PV Compensation Model Integrating Dynamic Tariff Pricing for Maximized Techno-Economic Impact." *Journal of Renewable Energy and Smart Grid Technology*. Uses a 21-year PV life, inverter replacement every 15 years and CAPEX of RM2–2.5 million/MW.  
   <https://doi.org/10.69650/rast.2026.265437>

## How the reviewed defaults were set

The defaults aim to describe a marginal, competitively bid LSS5-style project rather than an attractive or pessimistic case.

| Parameter(s) | Reviewed default | Basis |
|---|---|---|
| `capacity_mwp` | 30 MWp | Synthetic example matching the scale of the ERS Energy worked example. |
| `ppa_term_years` | 21 years | LSS SPPA term in reference 1; LSS5 PPAs in reference 3. |
| `specific_yield_kwh_per_kwp_year` | 1,350 kWh/kWp/year | Top of the 1,200–1,350 Peninsular Malaysia range in reference 4. |
| `degradation_rate_pct_per_year` | 0.5%/year | Median field degradation in reference 6. Latest-year output is reduced from year 2. |
| `ppa_tariff_rm_per_kwh` | RM0.16/kWh | Mid-range planning choice within the 13.75–18 sen/kWh LSS5/LSS5+ range in reference 2; consistent with the ~15 sen example in reference 4. |
| `epc_cost_rm_per_wp`, grid, development | RM1.30 + RM0.20 + RM0.15 per Wp | Allocation calibrated so total project cost is about RM2.3 million/MWac at an assumed 1.3 DC/AC ratio (reference 3). The split is a planning assumption. |
| `contingency_pct`, `financing_cost_pct` | 5.0%, 3.0% | Author planning assumptions. |
| `om_cost_rm_per_mwp_year` + `land_and_admin_cost_rm_per_mwp_year` | RM15,000 + RM10,000 per MWp/year | Split is a planning assumption. With insurance, year-1 OPEX is about RM30,300/MWp/year, matching the order of magnitude of RM30/kWp/year in reference 5. |
| `insurance_pct_of_project_cost_per_year` | 0.30%/year | Author planning assumption. |
| `opex_inflation_pct_per_year` | 2.5%/year | Author planning assumption. |
| `replacement_cost_rm_per_mwp` | RM75,000/MWp (year-1 RM) | Author planning assumption; funded through the annual maintenance reserve. |
| `replacement_interval_years` | 15 years | Inverter replacement interval in reference 7. |
| `gearing_pct` | 75% | 75/25 debt/equity in reference 4; the same source cites 70–80% LTV as typical. |
| `interest_rate_pct_per_year` | 5.5%/year | Indicative 30 MWp project finance rate in reference 4. |
| `debt_tenor_years` | 18 years | Indicative non-recourse debt tenor in reference 4. |
| `dscr_covenant_x` | 1.20x | Author planning assumption for a display-only warning. It is not a covenant from any transaction. |
| `discount_rate_pct` | 8.0%/year | RHB's 8% project IRR assumption in reference 3. |
| `equity_hurdle_rate_pct` | 12.0%/year | Upper end of the 8.5–12% indicative equity IRR range in reference 4. |

### Units and conversions

The model uses DC capacity in MWp and unit costs in RM/Wp, while the capex benchmarks are often quoted per MWac. At the assumed 1.3 DC/AC ratio, 30 MWp corresponds to about 23.1 MWac. The EPC, grid and development allocations therefore produce:

- total project cost ≈ **RM1.77/Wp** = **RM1.77 million/MWp**;
- equivalent cost ≈ **RM2.30 million/MWac**.

The DC/AC ratio is not a model input; it is only a bridge used to compare the per-Wp cost to per-MWac market benchmarks.

## Illustrative result at reviewed defaults

Base scenario, before any overlay:

| Metric | Value |
|---|---:|
| Total project cost | RM53.17 million |
| First-year energy | 40,500 MWh |
| Project NPV at 8% | −RM2.59 million |
| Project IRR | 7.32% |
| Equity IRR (75% debt) | 10.85% |
| LCOE / project-NPV breakeven tariff | RM0.1666/kWh |
| Tariff meeting the 12% equity hurdle | RM0.1634/kWh |
| Minimum / average DSCR | 1.28x / 1.38x |

These are outputs of the illustrative inputs, not forecasts of any project or of LSS5/5+ outcomes. The base project IRR is close to the upper end of the 5–7% industry range reported in reference 2; leverage lifts the equity IRR into the lower part of the 8.5–12% range in reference 4.

## Limits and review needs

- The reviewed defaults are **not** a substitute for project-specific feasibility work, lender due diligence, energy-yield assessment or tax advice.
- Tariffs, module prices and financing conditions moved quickly through the LSS5/LSS5+ cycle. Recheck references 1–4 before relying on the defaults for a new decision.
- O&M, insurance, inflation, contingency, financing fees/IDC, replacement cost, the DSCR warning threshold, and the split of cost lines are planning assumptions with no direct public benchmark.
- The model is pre-tax and excludes incentives, residual value and post-PPA revenue. Do not compare its pre-tax equity IRR directly with after-tax investor return targets.
