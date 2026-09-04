# Housing Markets and Veteran Homelessness — Analysis Pipeline

Replication code and derived data for the paper *"Housing markets and veteran
homelessness: Evidence from U.S. Continuum of Care."*

The pipeline converts raw county-level ACS data, HUD Point-in-Time (PIT)
homeless counts, and IPUMS PUMS microdata into a Continuum-of-Care (CoC) level
panel (2010–2023, excluding 2020), and runs the paper's six fixed-effects
panel regression models plus robustness checks. The main pipeline is Python;
the Stata do-files used for PUMS processing and the regression specification
are included under `stata/`.

---

## Repository structure

```
├── code/
│   ├── 01_acs_and_homeless_pipeline.py   # ACS county → CoC aggregation + HUD PIT counts
│   ├── 02_pums_pipeline.py               # IPUMS PUMS microdata → CoC (optional, large files)
│   ├── 03_merge_and_regress.py           # Merge + six fixed-effects models (Tables 1–2)
│   ├── 04_state_cluster_and_vif.py       # State-clustered robustness (Table 3) + VIFs (Table 4)
│   └── regression.py                     # Panel FE engine with cluster-robust SEs (NumPy/pandas)
├── stata/
│   ├── pums_burden_welfare_disability.do  # PUMS microdata → CoC burden/welfare/disability rates
│   ├── pums_no_ownership_split.do         # Variant of the above without the ownership split
│   └── merge_and_regressions.do           # Merge CoC-level datasets + regression specification
└── output/
    ├── acs_homeless_panel.csv            # CoC-year panel: ACS variables + homeless counts
    ├── merged_panel.csv                  # Regression-ready dataset (ACS + PUMS merged)
    ├── regression_results.txt            # Six model results (CoC-clustered SEs) — Table 2
    ├── table1_stats.txt                  # Descriptive statistics — Table 1
    ├── table3_state_clustered.txt        # State-clustered robustness — Table 3
    └── table4_vif.txt                    # Variance inflation factors — Table 4
```

---

## Data requirements

Raw data are not redistributed here; download them from the original sources
and place them in the folders the scripts read from (see the `BASE` path at
the top of `code/01_acs_and_homeless_pipeline.py`).

| Source | Files | Purpose |
|--------|-------|---------|
| ACS 1-year estimates | `ACSDP1Y{year}.DP04-Data.csv` (housing), `DP03` (income/unemployment), `DP05` (demographics) | County-level variables |
| Veteran ACS tables | `ACSDT1Y{year}.B21001/B21004/B21005/B21007-Data.csv`, `ACSSPP1Y{year}.S0201-Data.csv` | Veteran-specific demographics |
| HUD PIT counts | `Homeless-Counts-by-CoC/{year}.csv` | Homelessness counts by CoC |
| IPUMS PUMS | `usa_00011.dta`, `usa_00012.dta` (~2–3 GB each) | Burden / welfare / disability rates |
| Crosswalks | `county_coc_match.csv`, `puma_to_county.dta` | County→CoC and PUMA→county aggregation |

> The PUMS step is optional: if `coc_vetsplit_424.dta` (produced by
> `stata/pums_burden_welfare_disability.do`) is available, `03_merge_and_regress.py` can use it
> directly instead of `02_pums_pipeline.py`'s output.

---

## Running the pipeline

```bash
cd code
python 01_acs_and_homeless_pipeline.py    # ~2 min  → output/acs_homeless_panel.csv
python 02_pums_pipeline.py                # optional → output/pums_coc_wide.csv
python 03_merge_and_regress.py            # merges, builds variables, runs Tables 1–2
python 04_state_cluster_and_vif.py        # Tables 3–4
```

All scripts are pure Python (pandas + NumPy); no Stata licence is required to
reproduce the tables.

---

## Regression engine

`regression.py` implements entity fixed-effects OLS with cluster-robust
standard errors, mirroring Stata's `reghdfe …, absorb(coc) vce(cluster coc)`:

1. **Within transformation** — demean all variables by CoC to absorb fixed effects.
2. **OLS on demeaned data** — standard matrix formula.
3. **Overall R²** — estimated fixed effects added back to predicted values.
4. **Cluster-robust variance** — sandwich estimator with CoC-level score sums
   (Cameron–Miller / Liang–Zeger). P-values are two-tailed normal
   approximations (large sample: >3,000 CoC-year observations per model).

---

## Data handling notes

- **Median rent ACS column by year.** The Census Bureau reorganised the DP04
  table between 2014 and 2015: the median gross rent estimate is DP04_0132E
  for 2010–2014 and DP04_0134E for 2015–2023. The pipeline selects the column
  year by year.
- **Respective-population rates.** The dependent variable is the homeless rate
  per 10,000 of the *respective* population — veteran homeless ÷ veteran
  population and non-veteran homeless ÷ non-veteran population (ACS B21001) —
  and models use `ln(1 + rate)`. Rows with a zero or missing population
  denominator are dropped.
- **Weighted aggregation.** Counts (population, poverty, unemployment) are
  summed with crosswalk weights; rates and medians (income, rent, vacancy) are
  weight-averaged, dividing by the sum of weights of counties with data for
  that variable.
- **Connecticut 2022–2023.** Connecticut replaced counties with planning
  regions as county-equivalents in the 2022 ACS (FIPS 09001–09015 →
  09110–09190), which the 2017 county→CoC crosswalk cannot match; those
  CoC-years are excluded.

---

## Citation

If you use this code or the derived datasets, please cite the paper.
