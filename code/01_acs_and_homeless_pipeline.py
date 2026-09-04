"""
01_acs_and_homeless_pipeline.py
===============================

Converts raw county-level ACS data and HUD homeless counts to
CoC-level panel data.

DATA HANDLING NOTES
-------------------
1. Median rent ACS column is selected year by year.  The Census Bureau
   reorganised the DP04 table between 2014 and 2015: for 2010-2014 the
   median gross rent estimate is DP04_0132E; for 2015-2023 it is
   DP04_0134E.
2. own_vacancy_rate reads DP04_0004E (estimate).
3. Income variables from ACS table B21004 are already in dollars.
4. pct_cnty_pop_coc is divided by 100 on load so it is always a decimal
   weight.
5. Rate variables and count variables are aggregated differently: rates
   are multiplied by the weight and divided by the sum of weights
   (weighted average); counts are multiplied by the weight and summed
   (true aggregation).
6. Homeless rates are computed per 10,000 of the respective population
   (veteran homeless / veteran population; non-veteran homeless /
   non-veteran population; both populations from ACS table B21001).
   Rows with a zero or missing population denominator are dropped.
7. Connecticut replaced its counties with planning regions in the 2022
   ACS (FIPS 09001-09015 -> 09110-09190), which the 2017 county-to-CoC
   crosswalk cannot match; Connecticut CoC-years for 2022-2023 are
   therefore excluded.

OUTPUT
------
  ../output/acs_homeless_panel.csv
  Long-format panel data with one row per (coc_number, year).
"""
import os
import pandas as pd
import numpy as np
from functools import reduce
import warnings
warnings.filterwarnings("ignore")

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------
BASE = "/Users/ellali/Documents/JEI_VH_Research_Mega_Folder/VeteranHomelessness"
YEARS = [y for y in range(2010, 2024) if y != 2020]
OUTDIR = os.path.join(os.path.dirname(__file__), "..", "output")
os.makedirs(OUTDIR, exist_ok=True)

# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def load_county_to_coc():
    """Load crosswalk and ensure pct_cnty_pop_coc is a decimal (0–1)."""
    df = pd.read_csv(
        os.path.join(BASE, "county_coc_match.csv"),
        encoding="ISO-8859-1"
    )
    df = df.dropna(subset=["county_fips", "pct_cnty_pop_coc"]).copy()
    df["county_fips"] = df["county_fips"].astype(float).astype(int)
    # If the column is already decimal this is a no-op; if it is a whole
    # number (e.g. 85.0) we divide by 100.
    if df["pct_cnty_pop_coc"].max() > 1.0:
        df["pct_cnty_pop_coc"] = df["pct_cnty_pop_coc"] / 100.0
    return df


# ---------------------------------------------------------------------------
# STAGE 1:  Base county-level ACS (DP03, DP04, DP05)
# ---------------------------------------------------------------------------

def process_control_acs():
    """Aggregate county-level ACS control variables to the CoC level."""
    county_to_coc = load_county_to_coc()
    county_merged = None

    for year in YEARS:
        # --- DP04: housing ------------------------------------------------
        dp04 = pd.read_csv(
            os.path.join(BASE, f"county_housing/ACSDP1Y{year}.DP04-Data.csv"),
            dtype=str
        ).drop(range(0, 53))

        # DP04_0004E is the estimate column
        dp04[f"{year}_own_vacancy_rate"] = (
            pd.to_numeric(dp04["DP04_0004E"], errors="coerce") / 100
        )
        dp04[f"{year}_rent_vacancy_rate"] = (
            pd.to_numeric(dp04["DP04_0005E"], errors="coerce") / 100
        )
        # CRITICAL: ACS reorganised the DP04 table in 2015.  For 2010-2014
        # the median rent estimate is DP04_0132E; for 2015-2023 it moved to
        # DP04_0134E.  Using the old column for 2015+ reads a *count* of units
        # in the $2,500-$2,999 bracket, which produced spurious "outliers"
        # (e.g. 64,311 for Los Angeles) and a collapsed median in 2015+.
        rent_col = "DP04_0132E" if year <= 2014 else "DP04_0134E"
        dp04[f"{year}_median_rent"] = pd.to_numeric(
            dp04[rent_col], errors="coerce"
        )
        # With the correct column the county-level median rent is naturally
        # clean (max = $2,797 in 2023), so no outlier capping is needed.

        dp04[f"{year}_own_units"] = (
            pd.to_numeric(dp04["DP04_0045E"], errors="coerce")
            / (1 - dp04[f"{year}_own_vacancy_rate"])
        )
        dp04[f"{year}_rent_units"] = (
            pd.to_numeric(dp04["DP04_0046E"], errors="coerce")
            / (1 - dp04[f"{year}_rent_vacancy_rate"])
        )
        dp04[f"{year}_rent_burden_rate"] = (
            pd.to_numeric(dp04["DP04_0140E"], errors="coerce")
            / dp04[f"{year}_rent_units"]
        )
        dp04[f"{year}_own_burden_rate"] = (
            pd.to_numeric(dp04["DP04_0113E"], errors="coerce")
            / dp04[f"{year}_own_units"]
        )
        dp04[f"{year}_housing"] = pd.to_numeric(
            dp04["DP04_0001E"], errors="coerce"
        )
        dp04["county_fips"] = dp04["GEO_ID"].str[-5:].astype(int)
        dp04 = dp04[[
            "county_fips",
            f"{year}_housing",
            f"{year}_own_units",
            f"{year}_rent_burden_rate",
            f"{year}_own_burden_rate",
            f"{year}_rent_units",
            f"{year}_own_vacancy_rate",
            f"{year}_rent_vacancy_rate",
            f"{year}_median_rent",
        ]]

        # --- DP05: demographics --------------------------------------------
        dp05 = pd.read_csv(
            os.path.join(BASE, f"county_pop/ACSDP1Y{year}.DP05-Data.csv"),
            dtype=str
        )
        dp05[f"{year}_black"] = pd.to_numeric(dp05["DP05_0033E"], errors="coerce")
        dp05[f"{year}_hispanic"] = pd.to_numeric(dp05["DP05_0065E"], errors="coerce")
        dp05[f"{year}_pop"] = pd.to_numeric(dp05["DP05_0001E"], errors="coerce")
        dp05 = dp05[dp05["GEO_ID"].str[-5:].str.isnumeric()]
        dp05["county_fips"] = dp05["GEO_ID"].str[-5:].astype(int)
        dp05 = dp05[["county_fips", f"{year}_pop", f"{year}_black", f"{year}_hispanic"]]

        # --- DP03: income, UE, poverty, welfare ----------------------------
        dp03 = pd.read_csv(
            os.path.join(BASE, f"DP03/ACSDP1Y{year}.DP03-Data.csv"),
            dtype=str
        )
        dp03[f"{year}_median_household_income"] = pd.to_numeric(
            dp03["DP03_0062E"], errors="coerce"
        )
        dp03[f"{year}_ue_rate"] = pd.to_numeric(
            dp03["DP03_0005PE"], errors="coerce"
        )
        dp03[f"{year}_ssi"] = pd.to_numeric(dp03["DP03_0070E"], errors="coerce")
        dp03[f"{year}_pub_assist"] = pd.to_numeric(dp03["DP03_0072E"], errors="coerce")
        dp03[f"{year}_total_household"] = pd.to_numeric(
            dp03["DP03_0051E"], errors="coerce"
        )
        dp03[f"pov_rate_{year}"] = pd.to_numeric(
            dp03["DP03_0119PE"], errors="coerce"
        )
        dp03 = dp03[dp03["GEO_ID"].astype(str).str[-5:].str.isnumeric()]
        dp03["county_fips"] = dp03["GEO_ID"].str[-5:].astype(int)
        dp03 = dp03[[
            "county_fips", f"pov_rate_{year}", f"{year}_total_household",
            f"{year}_median_household_income", f"{year}_ue_rate",
            f"{year}_ssi", f"{year}_pub_assist",
        ]]

        # merge year
        merged_year = reduce(
            lambda l, r: pd.merge(l, r, on="county_fips", how="outer"),
            [dp04, dp05, dp03]
        )
        merged_year = merged_year.dropna()  # original behaviour

        if county_merged is None:
            county_merged = merged_year
        else:
            county_merged = pd.merge(
                county_merged, merged_year, on="county_fips", how="outer"
            )

    # merge with county→CoC crosswalk
    merged = county_merged.merge(county_to_coc, on="county_fips", how="inner")
    merged = merged.dropna(how="any", subset=["pct_cnty_pop_coc"])

    # --- weight to CoC ---
    # rate variables: weighted average
    rate_cols = [
        "median_household_income", "median_rent", "ue_rate",
        "own_vacancy_rate", "rent_vacancy_rate",
        "own_burden_rate", "rent_burden_rate",
    ]
    # count variables: true sum
    count_cols = [
        "ssi", "total_household", "pub_assist", "black", "hispanic",
        "rent_units", "own_units", "pop", "housing",
    ]

    for year in YEARS:
        w = merged["pct_cnty_pop_coc"]
        for col in rate_cols:
            c = f"{year}_{col}"
            if c in merged.columns:
                merged[f"{year}_{col}_weighted"] = merged[c] * w
        for col in count_cols:
            c = f"{year}_{col}"
            if c in merged.columns:
                merged[f"{year}_{col}_coc"] = merged[c] * w
        if f"pov_rate_{year}" in merged.columns:
            merged[f"pov_rate_{year}_weighted"] = merged[f"pov_rate_{year}"] * w

    # aggregate by CoC
    coc_aggr = merged.groupby("coc_number", as_index=False).sum()

    # convert weighted sums back to proper CoC rates
    wsum = coc_aggr["pct_cnty_pop_coc"]
    for year in YEARS:
        for col in rate_cols:
            c = f"{year}_{col}_weighted"
            if c in coc_aggr.columns:
                coc_aggr[f"{year}_{col}_coc"] = coc_aggr[c] / wsum
        if f"pov_rate_{year}_weighted" in coc_aggr.columns:
            coc_aggr[f"pov_rate_{year}"] = (
                coc_aggr[f"pov_rate_{year}_weighted"] / wsum
            )

    return coc_aggr


# ---------------------------------------------------------------------------
# STAGE 2:  Veteran-specific county-level ACS
# ---------------------------------------------------------------------------

def process_veteran_acs():
    """Aggregate veteran-specific ACS variables (B21001/B21004) to the CoC level."""
    county_to_coc = load_county_to_coc()
    county_merged = None

    for year in YEARS:
        # vet percentage
        vet_pct = pd.read_csv(
            os.path.join(BASE, f"vet_pct/ACSSPP1Y{year}.S0201-Data.csv"),
            dtype=str
        )
        vet_pct[f"{year}_vet_pct"] = pd.to_numeric(
            vet_pct["S0201_110E"], errors="coerce"
        )
        vet_pct = vet_pct[vet_pct["GEO_ID"].str[-5:].str.isnumeric()]
        vet_pct["county_fips"] = vet_pct["GEO_ID"].str[-5:].astype(int)
        vet_pct = vet_pct[["county_fips", f"{year}_vet_pct"]]

        # vet population
        vet_pop = pd.read_csv(
            os.path.join(BASE, f"vet_pop/ACSDT1Y{year}.B21001-Data.csv"),
            dtype=str
        )
        vet_pop[f"{year}_vet_pop"] = pd.to_numeric(
            vet_pop["B21001_002E"], errors="coerce"
        )
        vet_pop[f"{year}_nonvet_pop"] = pd.to_numeric(
            vet_pop["B21001_003E"], errors="coerce"
        )
        vet_pop = vet_pop[vet_pop["GEO_ID"].str[-5:].str.isnumeric()]
        vet_pop["county_fips"] = vet_pop["GEO_ID"].str[-5:].astype(int)
        vet_pop = vet_pop[["county_fips", f"{year}_vet_pop", f"{year}_nonvet_pop"]]

        # black (veteran / nonvet)
        black = pd.read_csv(
            os.path.join(BASE, f"black/ACSDT1Y{year}.B21001B-Data.csv"),
            dtype=str
        )
        vet_black_cols = [f"B21001B_{i:03d}E" for i in
                          [4, 7, 10, 13, 16, 20, 23, 26, 29, 32]]
        nonvet_black_cols = [f"B21001B_{i:03d}E" for i in
                             [5, 8, 11, 14, 17, 21, 24, 27, 30, 33]]
        black[f"{year}_vet_black"] = sum(
            pd.to_numeric(black[c], errors="coerce") for c in vet_black_cols
        )
        black[f"{year}_nonvet_black"] = sum(
            pd.to_numeric(black[c], errors="coerce") for c in nonvet_black_cols
        )
        black = black[black["GEO_ID"].str[-5:].str.isnumeric()]
        black["county_fips"] = black["GEO_ID"].str[-5:].astype(int)
        black = black[["county_fips", f"{year}_vet_black", f"{year}_nonvet_black"]]

        # income (B21004 values are already in dollars)
        income = pd.read_csv(
            os.path.join(BASE, f"income/ACSDT1Y{year}.B21004-Data.csv"),
            dtype=str
        )
        income[f"{year}_vet_income"] = pd.to_numeric(
            income["B21004_002E"], errors="coerce"
        )
        # B21004_005E is already in dollars
        income[f"{year}_nonvet_income"] = pd.to_numeric(
            income["B21004_005E"], errors="coerce"
        )
        income = income[income["GEO_ID"].str[-5:].str.isnumeric()]
        income["county_fips"] = income["GEO_ID"].str[-5:].astype(int)
        income = income[["county_fips", f"{year}_vet_income", f"{year}_nonvet_income"]]

        # poverty
        pov = pd.read_csv(
            os.path.join(BASE, f"pov/ACSDT1Y{year}.B21007-Data.csv"),
            dtype=str
        )
        vet_pov_cols = ["B21007_004E", "B21007_019E", "B21007_034E", "B21007_049E"]
        nonvet_pov_cols = ["B21007_011E", "B21007_026E", "B21007_041E", "B21007_056E"]
        pov[f"{year}_vet_pov"] = sum(
            pd.to_numeric(pov[c], errors="coerce") for c in vet_pov_cols
        )
        pov[f"{year}_nonvet_pov"] = sum(
            pd.to_numeric(pov[c], errors="coerce") for c in nonvet_pov_cols
        )
        pov["GEO_ID"] = pov["GEO_ID"].astype(str)
        pov = pov[pov["GEO_ID"].str[-5:].str.isnumeric()]
        pov["county_fips"] = pov["GEO_ID"].str[-5:].astype(int)
        pov = pov[["county_fips", f"{year}_vet_pov", f"{year}_nonvet_pov"]]

        # unemployment
        ue = pd.read_csv(
            os.path.join(BASE, f"employ/ACSDT1Y{year}.B21005-Data.csv"),
            dtype=str
        )
        vet_ue_cols = ["B21005_006E", "B21005_017E", "B21005_028E"]
        nonvet_ue_cols = ["B21005_011E", "B21005_022E", "B21005_033E"]
        ue[f"{year}_vet_ue"] = sum(
            pd.to_numeric(ue[c], errors="coerce") for c in vet_ue_cols
        )
        ue[f"{year}_nonvet_ue"] = sum(
            pd.to_numeric(ue[c], errors="coerce") for c in nonvet_ue_cols
        )
        ue["GEO_ID"] = ue["GEO_ID"].astype(str)
        ue = ue[ue["GEO_ID"].str[-5:].str.isnumeric()]
        ue["county_fips"] = ue["GEO_ID"].str[-5:].astype(int)
        ue = ue[["county_fips", f"{year}_vet_ue", f"{year}_nonvet_ue"]]

        dfs = [vet_pct, vet_pop, black, income, pov, ue]
        merged_year = reduce(
            lambda l, r: pd.merge(l, r, on="county_fips", how="outer"), dfs
        )

        if county_merged is None:
            county_merged = merged_year
        else:
            county_merged = pd.merge(
                county_merged, merged_year, on="county_fips", how="outer"
            )

    # convert to CoC
    merged = county_merged.merge(county_to_coc, on="county_fips", how="inner")
    # NOTE: we deliberately do NOT dropna on pct here – the original did not.

    # Per-variable weight denominators for the level variables (income,
    # vet_pct): a county may appear in the veteran merge (e.g. via S0201 or
    # B21001) while lacking B21004 income data.  Its weight must then be
    # excluded from the income denominator, otherwise the weighted average
    # is diluted (e.g. TX-624 2010 came out at half of Wichita County's true
    # median income because a second covered county had no B21004 row).
    merged["w_base"] = merged["pct_cnty_pop_coc"]
    for year in YEARS:
        for prefix in ["vet", "nonvet"]:
            merged[f"{year}_{prefix}_income_w"] = merged["w_base"].where(
                merged[f"{year}_{prefix}_income"].notna(), 0.0
            )
        merged[f"{year}_vet_pct_w"] = merged["w_base"].where(
            merged[f"{year}_vet_pct"].notna(), 0.0
        )

    vet_cols = ["black", "income", "pov", "ue", "pop"]
    for year in YEARS:
        merged[f"{year}_vet_pct"] = (
            merged[f"{year}_vet_pct"] * merged["pct_cnty_pop_coc"]
        )
        for col in vet_cols:
            merged[f"{year}_vet_{col}"] = (
                merged[f"{year}_vet_{col}"] * merged["pct_cnty_pop_coc"]
            )
            merged[f"{year}_nonvet_{col}"] = (
                merged[f"{year}_nonvet_{col}"] * merged["pct_cnty_pop_coc"]
            )

    coc_aggr = merged.groupby("coc_number", as_index=False).sum()

    # income is a MEDIAN and vet_pct is a PERCENTAGE, so the weighted
    # sums above must be converted to weighted AVERAGES by dividing by the
    # total weight (same normalisation Stage 1 applies to median rent).
    # Without this division, multi-county CoCs (e.g. TX-607, GA-501) get the
    # SUM of their counties' median incomes — millions of dollars — which
    # inflated Table 1 income means to $104k/$75k with huge SDs.
    # The denominator is the PER-VARIABLE weight sum (see above): only
    # counties that actually have data for that variable count.
    # Counts (pop, black, pov, ue) are correctly represented as weighted
    # sums and are only used in ratios (rate = count/pop), where any common
    # normalisation would cancel out, so they are left untouched.
    for year in YEARS:
        for prefix in ["vet", "nonvet"]:
            c = f"{year}_{prefix}_income"
            cw = f"{year}_{prefix}_income_w"
            if c in coc_aggr.columns:
                coc_aggr[c] = coc_aggr[c] / coc_aggr[cw].replace(0, np.nan)
        if f"{year}_vet_pct" in coc_aggr.columns:
            coc_aggr[f"{year}_vet_pct"] = (
                coc_aggr[f"{year}_vet_pct"]
                / coc_aggr[f"{year}_vet_pct_w"].replace(0, np.nan)
            )
    return coc_aggr


# ---------------------------------------------------------------------------
# STAGE 3:  Homelessness counts (HUD PIT)
# ---------------------------------------------------------------------------

def process_homeless():
    """Aggregate HUD homeless counts to the CoC level."""
    columns_to_extract = {
        "Overall Homeless": "homelessness",
        "Overall Homeless - Over 64": "homeless_over_64",
        "Overall Homeless Veterans": "homeless_veterans",
        "Overall Chronically Homeless": "homeless_chronic",
    }
    hm_final = None

    for i in YEARS:
        fp = os.path.join(BASE, "Homeless-Counts-by-CoC", f"{i}.csv")
        if not os.path.exists(fp):
            continue
        data = pd.read_csv(fp, encoding="ISO-8859-1")
        rdict = {"CoC Number": "coc_number"}
        for old, new in columns_to_extract.items():
            rdict[old] = f"{i}_{new}"
        data.rename(columns=rdict, inplace=True)
        selected = ["coc_number"] + [
            f"{i}_{c}" for c in columns_to_extract.values()
            if f"{i}_{c}" in data.columns
        ]
        data = data[selected]
        # clean commas
        for col in selected:
            if col != "coc_number":
                data[col] = (
                    data[col].astype(str).str.replace(",", "").str.strip()
                )
                data[col] = pd.to_numeric(data[col], errors="coerce")

        if i != 2010 and f"{i}_homelessness" in data.columns and f"{i}_homeless_veterans" in data.columns:
            data[f"{i}_nonveterans"] = (
                data[f"{i}_homelessness"] - data[f"{i}_homeless_veterans"]
            )

        hm_final = data if hm_final is None else hm_final.merge(
            data, on="coc_number", how="outer"
        )
    return hm_final


# ---------------------------------------------------------------------------
# STAGE 4:  Merge all branches and compute derived variables
# ---------------------------------------------------------------------------

def merge_all(ctrl_coc, vet_coc, homeless_wide):
    """Merge ACS control, veteran ACS, and homeless counts into one wide
    panel, then compute all rates and per-capita variables."""

    # Reshape control ACS to long
    ctrl_long = ctrl_coc.melt(id_vars=["coc_number"], var_name="variable", value_name="value")
    extracted = ctrl_long["variable"].str.extract(
        r"(?:pov_rate_)?(\d{4})_(.*)|pov_rate_(\d{4})"
    )
    ctrl_long["year"] = extracted.bfill(axis=1).iloc[:, 0]
    ctrl_long["feature"] = extracted.bfill(axis=1).iloc[:, 1]
    ctrl_long = ctrl_long.dropna(subset=["year"])
    ctrl_long["year"] = pd.to_numeric(ctrl_long["year"])
    ctrl_long["value"] = pd.to_numeric(ctrl_long["value"], errors="coerce")
    ctrl_pivot = ctrl_long.pivot_table(
        index=["coc_number", "year"], columns="feature", values="value", aggfunc="first"
    ).reset_index()
    ctrl_pivot.columns.name = None

    # Reshape veteran ACS to long
    vet_long = vet_coc.melt(id_vars=["coc_number"], var_name="variable", value_name="value")
    extracted = vet_long["variable"].str.extract(r"(\d{4})_(.*)")
    vet_long["year"] = extracted[0]
    vet_long["feature"] = extracted[1]
    vet_long = vet_long.dropna(subset=["year"])
    vet_long["year"] = pd.to_numeric(vet_long["year"])
    vet_long["value"] = pd.to_numeric(vet_long["value"], errors="coerce")
    vet_pivot = vet_long.pivot_table(
        index=["coc_number", "year"], columns="feature", values="value", aggfunc="first"
    ).reset_index()
    vet_pivot.columns.name = None

    # Reshape homeless to long
    hm_long = homeless_wide.melt(id_vars=["coc_number"], var_name="variable", value_name="value")
    extracted = hm_long["variable"].str.extract(r"(\d{4})_(.*)")
    hm_long["year"] = extracted[0]
    hm_long["feature"] = extracted[1]
    hm_long = hm_long.dropna(subset=["year"])
    hm_long["year"] = pd.to_numeric(hm_long["year"])
    hm_long["value"] = pd.to_numeric(hm_long["value"], errors="coerce")
    hm_pivot = hm_long.pivot_table(
        index=["coc_number", "year"], columns="feature", values="value", aggfunc="first"
    ).reset_index()
    hm_pivot.columns.name = None

    # Merge everything
    df = ctrl_pivot.merge(hm_pivot, on=["coc_number", "year"], how="left")
    df = df.merge(vet_pivot, on=["coc_number", "year"], how="left")

    # Drop rows with zero or missing population to avoid division-by-zero
    # in the per-capita rates below.
    df = df[(df["pop_coc"] > 0) & (df["pop_coc"].notna())].copy()

    # Connecticut replaced its 8 counties with 9 planning regions as
    # county-equivalent geographies starting with the 2022 ACS (FIPS
    # 09001-09015 → 09110-09190).  The 2017 county→CoC crosswalk has no
    # planning-region codes, so Connecticut CoCs in 2022-2023 match only
    # tiny out-of-state slivers (e.g. CT-505 was represented by Putnam
    # County NY at 5.5% weight, producing pop_coc ≈ 5,437, median rent
    # ≈ $13.50 and vet income ≈ $380 — all garbage).  Drop those CoC-years.
    df = df[~((df["coc_number"].str.startswith("CT-")) & (df["year"] >= 2022))].copy()

    # ---- derived variables ----
    df["homeless_per10000"] = df.get("homelessness", np.nan) / df["pop_coc"] * 10000
    # CHANGED (author decision): the veteran and non-veteran homeless rates
    # use the RESPECTIVE subpopulations as denominators — veteran homeless
    # per 10,000 veterans (ACS B21001_002E, aggregated to CoC) and
    # non-veteran homeless per 10,000 non-veterans (B21001_003E) — matching
    # the paper's original Table 1 definition.  The overall rate above keeps
    # the total-population denominator.  np.where guards against zero or
    # missing subpopulations (NaN propagates and is dropped later by the
    # regression's dropna, instead of producing Inf).
    df["homeless_nonvet_per10000"] = np.where(
        (df["nonvet_pop"] > 0) & df["nonvet_pop"].notna(),
        df.get("nonveterans", np.nan) / df["nonvet_pop"] * 10000,
        np.nan,
    )
    df["homeless_vet_per10000"] = np.where(
        (df["vet_pop"] > 0) & df["vet_pop"].notna(),
        df.get("homeless_veterans", np.nan) / df["vet_pop"] * 10000,
        np.nan,
    )

    df["pub_assist_rate"] = df["pub_assist_coc"] / df["total_household_coc"]
    df["ssi_rate"] = df["ssi_coc"] / df["total_household_coc"]

    df["vet_black_rate"] = df["vet_black"] / df["vet_pop"]
    df["nonvet_black_rate"] = df["nonvet_black"] / df["nonvet_pop"]
    df["vet_ue_rate"] = df["vet_ue"] / df["vet_pop"]
    df["nonvet_ue_rate"] = df["nonvet_ue"] / df["nonvet_pop"]
    df["vet_pov_rate"] = df["vet_pov"] / df["vet_pop"]
    df["nonvet_pov_rate"] = df["nonvet_pov"] / df["nonvet_pop"]

    df["own_hpc"] = df["own_units_coc"] / df["pop_coc"]
    df["rent_hpc"] = df["rent_units_coc"] / df["pop_coc"]
    df["total_hpc"] = (df["own_units_coc"] + df["rent_units_coc"]) / df["pop_coc"]

    df["total_burden"] = (df["own_burden_rate_coc"] + df["rent_burden_rate_coc"]) / 2
    df["total_housing"] = df["own_units_coc"] + df["rent_units_coc"]

    # Log-transform homeless rates (+1 adjustment for zeros)
    df["ln_1_homeless_vet_per10000"] = np.log(df["homeless_vet_per10000"] + 1)
    df["ln_1_homeless_nonvet_per10000"] = np.log(df["homeless_nonvet_per10000"] + 1)

    # State FIPS from first two chars of CoC number
    df["state"] = df["coc_number"].str[:2]
    # Numeric coc id for convenience
    df["coc"] = df["coc_number"].astype("category").cat.codes

    return df


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Stage 1: Control ACS …")
    ctrl_coc = process_control_acs()
    print(f"  → {ctrl_coc['coc_number'].nunique()} CoCs")

    print("Stage 2: Veteran ACS …")
    vet_coc = process_veteran_acs()
    print(f"  → {vet_coc['coc_number'].nunique()} CoCs")

    print("Stage 3: Homeless counts …")
    homeless_wide = process_homeless()
    print(f"  → {homeless_wide['coc_number'].nunique()} CoCs with homeless data")

    print("Stage 4: Merge all …")
    df = merge_all(ctrl_coc, vet_coc, homeless_wide)
    print(f"  → {df.shape[0]} rows, {df.shape[1]} columns")

    out_path = os.path.join(OUTDIR, "acs_homeless_panel.csv")
    df.to_csv(out_path, index=False)
    print(f"Saved: {out_path}")

    # Quick sanity check: median_rent_coc
    m = df["median_rent_coc"].dropna()
    print(f"\nSanity check – median_rent_coc: mean=${m.mean():.2f}, median=${m.median():.2f}, max=${m.max():.2f}")
    print(f"Sanity check – nonvet_income: mean=${df['nonvet_income'].dropna().mean():.2f}, median=${df['nonvet_income'].dropna().median():.2f}")
    print(f"Sanity check – own_vacancy_rate_coc: mean={df['own_vacancy_rate_coc'].dropna().mean():.4f}")
    print(f"Sanity check – vet_income: mean=${df['vet_income'].dropna().mean():.2f}")
