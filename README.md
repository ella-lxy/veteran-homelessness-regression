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
│   ├── 04_state_cluster_and_vif.py       # State- and year-clustered robustness (Table 3) + VIFs (Table 4)
│   └── regression.py                     # Panel FE engine with one-/two-way cluster-robust SEs (NumPy/pandas)
├── stata/
│   ├── pums_burden_welfare_disability.do  # PUMS microdata → CoC burden/welfare/disability rates
│   ├── pums_no_ownership_split.do         # Variant of the above without the ownership split
│   ├── merge_and_regressions.do           # Merge CoC-level datasets + regression specification
│   └── run_tables_2_3.do                  # Reghdfe check of Tables 2–3 on output/merged_panel.csv
└── output/
    ├── acs_homeless_panel.csv            # CoC-year panel: ACS variables + homeless counts
    ├── merged_panel.csv                  # Regression-ready dataset (ACS + PUMS merged)
    ├── regression_results.txt            # Six model results (SEs clustered by CoC and year) — Table 2
    ├── table1_stats.txt                  # Descriptive statistics — Table 1
    ├── table3_state_clustered.txt        # State and year clustered robustness — Table 3
    ├── table4_vif.txt                    # Variance inflation factors — Table 4
    ├── table2_stata_reghdfe.csv          # Stata reghdfe Table 2 estimates/SEs/p-values
    └── table3_stata_reghdfe.csv          # Stata reghdfe Table 3 estimates/SEs/p-values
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

To cross-check Tables 2 and 3 in Stata on the same `merged_panel.csv` sample
(requires `reghdfe`: `ssc install reghdfe`):

```bash
cd stata
stata-mp -b do run_tables_2_3.do          # → output/table2_stata_reghdfe.csv, table3_stata_reghdfe.csv
```

---

## Regression engine

`regression.py` implements entity (CoC) fixed-effects OLS with one-way or
two-way cluster-robust standard errors, mirroring Stata's
`reghdfe …, absorb(coc) vce(cluster coc year) keepsingletons` for Table 2 and
`vce(cluster state year)` for Table 3. Two-way clustering is used so inference
accounts for both serial correlation within CoCs and cross-sectional
dependence across CoCs in the same year; it does **not** add year fixed
effects to the model (only CoC fixed effects are absorbed).

1. **Within transformation** — demean all variables by CoC to absorb fixed effects.
2. **OLS on demeaned data** — standard matrix formula.
3. **Overall R²** — estimated fixed effects added back to predicted values.
4. **Cluster-robust variance** — Cameron–Gelbach–Miller inclusion–exclusion
   sandwich (`M1 + M2 − M12`) with `reghdfe`'s small-sample adjustment
   `q = ((N−1)/(N−k−1)) · (Gmin/(Gmin−1))` (where `Gmin` is the smaller number
   of clusters across the two dimensions) and eigenvalue-based
   positive-semidefinite correction. P-values are two-tailed Student-t with
   `df = Gmin − 1`.
   - Table 2 (CoC and year): 12 year clusters → `Gmin = 12`, `df = 11`.
     Because the number of year clusters is small, t critical values are
     conservative (e.g. 2.201 at the 5% level), and standard errors are
     generally wider than under one-way CoC clustering.
   - Table 3 (state and year): 12 year clusters are likewise `Gmin` → `df = 11`.
5. **Singleton CoCs** — retained in the sample (`keepsingletons` convention);
   singleton groups contribute zero to within-group score sums and only affect
   `N` and the small-sample adjustment.

Python and Stata (`run_tables_2_3.do`) were verified on identical samples: all
108 coefficients (54 per table) match on significance stars, with maximum
standard-error relative difference below `2e-7`.

---

## Data handling notes

- **Sample years in estimation.** The panel build spans 2010–2023 (ACS 1-year
  data; 2020 is absent from ACS 1-year and dropped from the pipeline). One-year
  lags drop 2010, and the estimation samples in `merged_panel.csv` cover
  **2011–2019, 2021, and 2022–2023** — i.e., 12 distinct years (year clusters =
  12). PIT year 2021 is currently present in the estimation sample.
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
