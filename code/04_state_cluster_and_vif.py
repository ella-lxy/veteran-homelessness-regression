"""
04_state_cluster_and_vif.py
===========================

Robustness outputs (Tables 3 and 4):

  ../output/table3_state_clustered.txt
      The six main panel models re-run with standard errors clustered by
      state and year (two-way clustering; same engine as 03_merge_and_regress.py).

  ../output/table4_vif.txt
      Variance inflation factors per model.  For each model, on that
      model's estimation sample (dropna on y + x + coc_number), VIF_j =
      1 / (1 - R^2_j) where R^2_j comes from regressing X_j on the
      remaining X's with an intercept (pooled OLS style).

Inputs
------
  ../output/merged_panel.csv   (from 03_merge_and_regress.py)
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from regression import panel_fe_clustered, format_results

INDIR = os.path.join(os.path.dirname(__file__), "..", "output")
OUTDIR = INDIR

# Same six specs as 03_merge_and_regress.py
SPECS = [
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


def main():
    df = pd.read_csv(os.path.join(INDIR, "merged_panel.csv"))
    df['coc_number'] = df['coc_number'].astype(str).str.strip()
    print(f"Merged panel: {df.shape}")

    # ---- TABLE 3: state- and year-clustered robustness ----
    lines = []
    for y, x, label in SPECS:
        res = panel_fe_clustered(df, y, x, "coc_number", cluster_col="state", cluster_col2="year")
        block = format_results(res, f"STATE AND YEAR CLUSTERED: {label}")
        print(block)
        lines.append(block)

    t3_path = os.path.join(OUTDIR, "table3_state_clustered.txt")
    with open(t3_path, "w") as f:
        f.write("\n\n".join(lines))
    print(f"\nState-clustered results saved to: {t3_path}")

    # ---- TABLE 4: VIFs ----
    vif_lines = []
    for y, x, label in SPECS:
        sample = df.dropna(subset=[y] + x + ["coc_number"])
        X = sample[x].values.astype(float)
        n, k = X.shape
        vifs = {}
        for j, name in enumerate(x):
            yj = X[:, j]
            Xo = np.delete(X, j, axis=1)
            Xo = np.column_stack([np.ones(n), Xo])  # intercept
            beta, *_ = np.linalg.lstsq(Xo, yj, rcond=None)
            resid = yj - Xo @ beta
            ss_res = np.sum(resid ** 2)
            ss_tot = np.sum((yj - yj.mean()) ** 2)
            r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
            vifs[name] = 1.0 / (1.0 - r2)
        mean_vif = float(np.mean(list(vifs.values())))

        block_lines = ["=" * 60, f"  VIF: {label}", "=" * 60]
        block_lines.append(f"  {'Variable':<28} {'VIF':>10}")
        block_lines.append(f"  {'-'*28} {'-'*10}")
        for name in x:
            block_lines.append(f"  {name:<28} {vifs[name]:10.2f}")
        block_lines.append(f"  {'Mean VIF':<28} {mean_vif:10.2f}")
        block_lines.append(f"  N={n}")
        block = "\n".join(block_lines)
        print(block)
        vif_lines.append(block)

    t4_path = os.path.join(OUTDIR, "table4_vif.txt")
    with open(t4_path, "w") as f:
        f.write("\n\n".join(vif_lines))
    print(f"\nVIFs saved to: {t4_path}")


if __name__ == "__main__":
    main()
