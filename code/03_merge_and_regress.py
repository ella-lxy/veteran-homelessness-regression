"""
03_merge_and_regress.py
=======================

Merges the ACS/homeless panel with the PUMS microdata output,
creates all derived regression variables, and runs the six main panel
regression models.

Inputs
------
  ../output/acs_homeless_panel.csv   (from 01_acs_and_homeless_pipeline.py)
  Either:
    - ../output/pums_coc_wide.csv          (from 02_pums_pipeline.py), OR
    - coc_vetsplit_424.dta produced by the Stata pipeline (stata/pums_burden_welfare_disability.do)

Output
------
  ../output/merged_panel.csv
  ../output/regression_results.txt
  ../output/table1_stats.txt
"""
import os
import sys
import pandas as pd
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from regression import panel_fe_clustered, format_results

INDIR = os.path.join(os.path.dirname(__file__), "..", "output")
OUTDIR = INDIR


def load_pums():
    """Load PUMS data.  Prefer the pre-built Stata file if it exists."""
    stata_path = "/Users/ellali/Documents/JEI_VH_Research_Mega_Folder/VeteranHomelessness/coc_vetsplit_424.dta"
    csv_path = os.path.join(INDIR, "pums_coc_wide.csv")

    if os.path.exists(stata_path):
        print(f"Loading PUMS from Stata file: {stata_path}")
        pums = pd.read_stata(stata_path)
    elif os.path.exists(csv_path):
        print(f"Loading PUMS from CSV: {csv_path}")
        pums = pd.read_csv(csv_path)
    else:
        raise FileNotFoundError(
            "No PUMS data found.  Run 02_pums_pipeline.py or place "
            "coc_vetsplit_424.dta in the VeteranHomelessness folder."
        )

    pums['coc_number'] = pums['coc_number'].astype(str).str.strip()
    pums['year'] = pd.to_numeric(pums['year'])

    # Merge steps (equivalent to stata/merge_and_regressions.do)
    vet_map = {'not a veteran': 1, 'veteran': 2}
    pums = pums[pums['vetstat'].isin(vet_map.keys())].copy()
    pums['vetstat'] = pums['vetstat'].map(vet_map)

    drop_cols = ['wel_cocwt', 'poor_cocwt', 'perwt_cocwt', 'pct_float']
    pums = pums.drop(columns=[c for c in drop_cols if c in pums.columns])

    rename_map = {c: c.replace('_cocwt', '') for c in pums.columns if c.endswith('_cocwt')}
    pums = pums.rename(columns=rename_map)

    pums_wide = pums.pivot_table(
        index=['coc_number', 'year'],
        columns='vetstat',
        values=[c for c in pums.columns if c not in ['coc_number', 'year', 'vetstat']]
    ).reset_index()

    pums_wide.columns = [
        f'{col[0]}_nonvet' if col[1] == 1 else f'{col[0]}_vet' if col[1] == 2 else col[0]
        for col in pums_wide.columns
    ]
    return pums_wide


def main():
    # Load ACS data
    acs = pd.read_csv(os.path.join(INDIR, "acs_homeless_panel.csv"))
    acs['coc_number'] = acs['coc_number'].astype(str).str.strip()
    acs['year'] = pd.to_numeric(acs['year'])
    print(f"ACS data: {acs.shape}")

    # Load PUMS
    pums_wide = load_pums()
    print(f"PUMS wide: {pums_wide.shape}")

    # Merge (inner join — drop rows not present in both)
    df = acs.merge(pums_wide, on=['coc_number', 'year'], how='inner')
    print(f"Merged: {df.shape}")

    # Derived variables (from merge_and_regressions.do)
    df['ln_1_homeless_vet_per10000'] = np.log(df['homeless_vet_per10000'] + 1)
    df['ln_1_homeless_nonvet_per10000'] = np.log(df['homeless_nonvet_per10000'] + 1)
    df['norm_poverty_nonvet'] = 502 - df['poverty_nonvet']
    df['norm_poverty_vet'] = 502 - df['poverty_vet']
    df['norm_empstat_nonvet'] = 3 - df['empstat_nonvet']
    df['norm_empstat_vet'] = 3 - df['empstat_vet']
    df['coc'] = df['coc_number'].astype('category').cat.codes

    # Lagged vacancy rates
    df = df.sort_values(['coc_number', 'year'])
    df['L_own_vacancy_rate_coc'] = df.groupby('coc_number')['own_vacancy_rate_coc'].shift(1)
    df['L_rent_vacancy_rate_coc'] = df.groupby('coc_number')['rent_vacancy_rate_coc'].shift(1)

    # Save merged dataset
    df.to_csv(os.path.join(OUTDIR, "merged_panel.csv"), index=False)
    print(f"Saved merged_panel.csv")

    # ---- REGRESSIONS ----
    specs = [
        ("ln_1_homeless_vet_per10000",
         ["own_hpc", "rent_hpc", "median_rent_coc", "vet_income", "vet_ue_rate",
          "vet_pov_rate", "vet_black_rate", "wel_poor_vet", "disb_vet"],
         "Vet Model 1: Housing Units"),
        ("ln_1_homeless_vet_per10000",
         ["ownbdnrt_vet", "rntbdnrt_vet", "median_rent_coc", "vet_income", "vet_ue_rate",
          "vet_pov_rate", "vet_black_rate", "wel_poor_vet", "disb_vet"],
         "Vet Model 2: Housing Burden"),
        ("ln_1_homeless_vet_per10000",
         ["L_own_vacancy_rate_coc", "L_rent_vacancy_rate_coc", "median_rent_coc",
          "vet_income", "vet_ue_rate", "vet_pov_rate", "vet_black_rate", "wel_poor_vet", "disb_vet"],
         "Vet Model 3: Lagged Vacancy Rates"),
        ("ln_1_homeless_nonvet_per10000",
         ["own_hpc", "rent_hpc", "median_rent_coc", "nonvet_income", "nonvet_ue_rate",
          "nonvet_pov_rate", "nonvet_black_rate", "wel_poor_nonvet", "disb_nonvet"],
         "Nonvet Model 1: Housing Units"),
        ("ln_1_homeless_nonvet_per10000",
         ["ownbdnrt_nonvet", "rntbdnrt_nonvet", "median_rent_coc", "nonvet_income", "nonvet_ue_rate",
          "nonvet_pov_rate", "nonvet_black_rate", "wel_poor_nonvet", "disb_nonvet"],
         "Nonvet Model 2: Housing Burden"),
        ("ln_1_homeless_nonvet_per10000",
         ["L_own_vacancy_rate_coc", "L_rent_vacancy_rate_coc", "median_rent_coc",
          "nonvet_income", "nonvet_ue_rate", "nonvet_pov_rate", "nonvet_black_rate",
          "wel_poor_nonvet", "disb_nonvet"],
         "Nonvet Model 3: Lagged Vacancy Rates"),
    ]

    lines = []
    for y, x, label in specs:
        res = panel_fe_clustered(df, y, x, "coc_number", cluster_col="coc_number", cluster_col2="year")
        block = format_results(res, f"{label} [SEs clustered by CoC and year]")
        print(block)
        lines.append(block)

    out_path = os.path.join(OUTDIR, "regression_results.txt")
    with open(out_path, "w") as f:
        f.write("\n\n".join(lines))
    print(f"\n\nResults saved to: {out_path}")

    # ---- TABLE 1 STATS ----
    vars_table = [
        ("homeless_vet_per10000", "Homeless Rate (Vet)"),
        ("homeless_nonvet_per10000", "Homeless Rate (Nonvet)"),
        ("own_hpc", "Ownership Units"),
        ("rent_hpc", "Rental Units"),
        ("own_vacancy_rate_coc", "Homeowner Vacancy Rate"),
        ("rent_vacancy_rate_coc", "Rental Vacancy Rate"),
        ("ownbdnrt_vet", "Homeowner Burden Rate (Vet)"),
        ("rntbdnrt_vet", "Rental Burden Rate (Vet)"),
        ("ownbdnrt_nonvet", "Homeowner Burden Rate (Nonvet)"),
        ("rntbdnrt_nonvet", "Rental Burden Rate (Nonvet)"),
        ("median_rent_coc", "Median Rent"),
        ("vet_income", "Income (Vet)"),
        ("nonvet_income", "Income (Nonvet)"),
        ("vet_ue_rate", "Unemployment (Vet)"),
        ("nonvet_ue_rate", "Unemployment (Nonvet)"),
        ("vet_pov_rate", "Poverty (Vet)"),
        ("nonvet_pov_rate", "Poverty (Nonvet)"),
        ("vet_black_rate", "Black (Vet)"),
        ("nonvet_black_rate", "Black (Nonvet)"),
        ("wel_poor_vet", "Welfare (Vet)"),
        ("wel_poor_nonvet", "Welfare (Nonvet)"),
    ]

    table_lines = ["Variable                           Mean          SD          N"]
    table_lines.append("-" * 55)
    for col, label in vars_table:
        if col in df.columns:
            s = df[col].dropna()
            table_lines.append(f"{label:<35} {s.mean():10.4f}  {s.std():10.4f}  {len(s)}")

    table_path = os.path.join(OUTDIR, "table1_stats.txt")
    with open(table_path, "w") as f:
        f.write("\n".join(table_lines))
    print(f"Table 1 stats saved to: {table_path}")


if __name__ == "__main__":
    main()
