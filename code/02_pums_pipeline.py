"""
02_pums_pipeline.py
===================

Python version of the PUMS microdata processing in `stata/pums_burden_welfare_disability.do`.

This script processes IPUMS PUMS microdata (usa_00011.dta + usa_00012.dta)
to create veteran/nonveteran burden rates, welfare rates, disability rates,
etc. at the CoC level.

DATA REQUIREMENTS
-----------------
- `usa_00011.dta`  (~2 GB)  – household-level PUMS extract
- `usa_00012.dta`  (~3 GB)  – person-level PUMS extract
- `puma_to_county.dta`       – PUMA-to-county allocation factors
- `county_coc_match.csv`     – county-to-CoC crosswalk

These files are too large to host on GitHub.  Users must download them from
IPUMS USA (https://usa.ipums.org) and place them in the `data/` directory.

If the raw PUMS files are unavailable, the script can be skipped and the
pre-built `coc_vetsplit_424.dta` (produced by the Stata pipeline: stata/pums_burden_welfare_disability.do)
can be used instead.
"""
import os
import pandas as pd
import numpy as np

BASE = "/Users/ellali/Documents/JEI_VH_Research_Mega_Folder/VeteranHomelessness"
OUTDIR = os.path.join(os.path.dirname(__file__), "..", "output")
os.makedirs(OUTDIR, exist_ok=True)


def load_county_to_coc():
    df = pd.read_csv(os.path.join(BASE, "county_coc_match.csv"), encoding="ISO-8859-1")
    df = df.dropna(subset=["county_fips", "pct_cnty_pop_coc"]).copy()
    df["county_fips"] = df["county_fips"].astype(float).astype(int)
    if df["pct_cnty_pop_coc"].max() > 1.0:
        df["pct_cnty_pop_coc"] = df["pct_cnty_pop_coc"] / 100.0
    return df


def main():
    # ---- Household-level PUMS (usa_00011.dta) ----
    print("Loading usa_00011.dta (household-level PUMS) …")
    pums_hh = pd.read_stata(os.path.join(BASE, "usa_00011.dta"), convert_categoricals=False)
    print(f"  → {len(pums_hh):,} rows")

    # Housing burden (only paying households)
    pums_hh["ownbdn"] = np.where(
        (pums_hh["mortamt1"] > 0) & (pums_hh["hhincome"] > 0)
        & ((pums_hh["mortamt1"] / pums_hh["hhincome"] * 12) > 0.3),
        1, 0
    )
    pums_hh["rentbdn"] = np.where(
        (pums_hh["rentgrs"] > 0) & (pums_hh["hhincome"] > 0)
        & ((pums_hh["rentgrs"] / pums_hh["hhincome"] * 12) > 0.3),
        1, 0
    )
    pums_hh["ownbdn_wt"] = pums_hh["ownbdn"] * pums_hh["hhwt"]
    pums_hh["rentbdn_wt"] = pums_hh["rentbdn"] * pums_hh["hhwt"]
    pums_hh["own_wt"] = np.where(
        (pums_hh["mortamt1"] > 0) & (pums_hh["hhincome"] > 0), pums_hh["hhwt"], 0
    )
    pums_hh["rent_wt"] = np.where(
        (pums_hh["rentgrs"] > 0) & (pums_hh["hhincome"] > 0), pums_hh["hhwt"], 0
    )

    hh_collapse = pums_hh.groupby(
        ["year", "statefip", "puma", "vetstat"]
    )[["ownbdn_wt", "own_wt", "rentbdn_wt", "rent_wt"]].sum().reset_index()

    # ---- Person-level PUMS (usa_00012.dta) ----
    print("Loading usa_00012.dta (person-level PUMS) …")
    pums_p = pd.read_stata(os.path.join(BASE, "usa_00012.dta"), convert_categoricals=False)
    pums_p = pums_p[pums_p["vetstat"] != 0].copy()
    print(f"  → {len(pums_p):,} rows")

    pums_p["disb"] = pums_p[["diffrem", "diffphys", "diffmob", "diffcare", "diffsens"]].isin([2]).any(axis=1).astype(int)
    pums_p["wel"] = np.where(
        (pums_p["poverty"] < 100) & (pums_p["incwelfr"] > 0), 1,
        np.where((pums_p["poverty"] < 100) & (pums_p["incwelfr"] == 0), 0, np.nan)
    )
    pums_p["poor"] = (pums_p["poverty"] < 100).astype(int)
    pums_p["poverty_norm"] = 502 - pums_p["poverty"]

    for var in ["educ", "empstat", "looking", "inctot", "poverty_norm",
                "vet01ltr", "vet90x01", "vet75x90", "disb", "wel", "poor"]:
        pums_p[f"{var}_wt"] = pums_p[var] * pums_p["perwt"]

    p_collapse = pums_p.groupby(["year", "statefip", "puma", "vetstat"])[
        [f"{v}_wt" for v in ["educ", "empstat", "looking", "inctot", "poverty_norm",
                               "vet01ltr", "vet90x01", "vet75x90", "disb", "wel", "poor"]] + ["perwt"]
    ].sum().reset_index()

    # Merge HH + Person
    pums_merged = pd.merge(p_collapse, hh_collapse,
                           on=["year", "statefip", "puma", "vetstat"], how="inner")
    pums_merged.rename(columns={"statefip": "state"}, inplace=True)

    # PUMA → County
    puma_to_county = pd.read_stata(os.path.join(BASE, "puma_to_county.dta"), convert_categoricals=False)
    pums_county = pums_merged.merge(puma_to_county, on=["state", "puma"], how="inner")

    wt_cols = [c for c in pums_county.columns if "_wt" in c or c in
               ["ownbdn_wt", "own_wt", "rentbdn_wt", "rent_wt", "perwt"]]
    for col in wt_cols:
        pums_county[col] = pums_county[col] * pums_county["afact"]

    pums_county = pums_county.groupby(["year", "countyfip", "vetstat"])[
        wt_cols + ["afact"]
    ].sum().reset_index()
    for col in wt_cols:
        pums_county[col] = pums_county[col] / pums_county["afact"]

    # County → CoC
    county_to_coc = load_county_to_coc()
    pums_coc = pums_county.merge(county_to_coc, left_on="countyfip", right_on="county_fips", how="inner")
    for col in wt_cols:
        pums_coc[f"{col}_coc"] = pums_coc[col] * pums_coc["pct_cnty_pop_coc"]

    coc_wt_cols = [f"{col}_coc" for col in wt_cols]
    pums_coc_final = pums_coc.groupby(["year", "coc_number", "vetstat"])[
        coc_wt_cols
    ].sum().reset_index()

    # Calculate final rates
    for var in ["educ", "empstat", "looking", "inctot", "poverty_norm",
                "vet01ltr", "vet90x01", "vet75x90", "disb", "wel", "poor"]:
        pums_coc_final[var] = pums_coc_final[f"{var}_wt_coc"] / pums_coc_final["perwt_coc"]

    pums_coc_final["wel_poor"] = pums_coc_final["wel_wt_coc"] / pums_coc_final["poor_wt_coc"]
    pums_coc_final["ownbdnrt"] = pums_coc_final["ownbdn_wt_coc"] / pums_coc_final["own_wt_coc"]
    pums_coc_final["rntbdnrt"] = pums_coc_final["rentbdn_wt_coc"] / pums_coc_final["rent_wt_coc"]
    pums_coc_final.rename(columns={"poverty_norm": "poverty"}, inplace=True)

    keep_vars = ["ownbdnrt", "rntbdnrt", "educ", "empstat", "looking", "inctot",
                 "poverty", "vet01ltr", "vet90x01", "vet75x90", "disb", "wel_poor"]
    pums_wide = pums_coc_final.pivot_table(
        index=["coc_number", "year"], columns="vetstat", values=keep_vars
    ).reset_index()
    pums_wide.columns = [
        f"{col[0]}_nonvet" if col[1] == 1 else f"{col[0]}_vet" if col[1] == 2 else col[0]
        for col in pums_wide.columns
    ]

    out_path = os.path.join(OUTDIR, "pums_coc_wide.csv")
    pums_wide.to_csv(out_path, index=False)
    print(f"Saved PUMS CoC-level data: {out_path}")


if __name__ == "__main__":
    main()
