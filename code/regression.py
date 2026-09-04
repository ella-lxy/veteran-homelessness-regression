"""
Pure-Python panel regression with entity fixed effects and cluster-robust
standard errors.  Replaces Stata's reghdfe + vce(cluster coc) when Stata is
not available.

The within-transformation (entity-demeaning) is used to absorb fixed effects.
Overall R² is computed by adding the estimated fixed effects back to the
predicted values.
"""
import math
import numpy as np
import pandas as pd
import pandas as pd


def panel_fe_clustered(df, y_col, x_cols, entity_col, cluster_col=None):
    """
    Entity fixed-effects OLS with cluster-robust standard errors.

    Parameters
    ----------
    df : pandas.DataFrame
    y_col : str
    x_cols : list[str]
    entity_col : str
        Column identifying the panel entity (e.g. 'coc_number').
    cluster_col : str, optional
        Column used for clustering.  Defaults to *entity_col*.

    Returns
    -------
    dict with keys:
        coef, se, t, p : dict mapping variable name → float
        r2_overall, r2_within, n_obs, clusters : float / int
    """
    if cluster_col is None:
        cluster_col = entity_col

    df = df.copy()
    df = df.dropna(subset=[y_col] + x_cols + [entity_col, cluster_col])
    n_obs = len(df)

    # --- within transformation (absorb fixed effects) ---
    for col in [y_col] + x_cols:
        df[f"{col}_dm"] = df[col] - df.groupby(entity_col)[col].transform("mean")

    y = df[y_col].values
    y_dm = df[f"{y_col}_dm"].values
    X_dm = df[[f"{c}_dm" for c in x_cols]].values

    # OLS on demeaned data
    XtX = X_dm.T @ X_dm
    XtX_inv = np.linalg.inv(XtX)
    beta = XtX_inv @ (X_dm.T @ y_dm)

    # ---- recover fixed effects for overall R² ----
    group_y = df.groupby(entity_col)[y_col].transform("mean")
    group_X = df.groupby(entity_col)[x_cols].transform("mean")
    fe = group_y.values - group_X.values @ beta

    yhat = df[x_cols].values @ beta + fe
    resid = y - yhat

    # overall R²
    ss_res = np.sum(resid ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r2_overall = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0

    # within R²
    ss_res_w = np.sum((y_dm - X_dm @ beta) ** 2)
    ss_tot_w = np.sum(y_dm ** 2)
    r2_within = 1 - ss_res_w / ss_tot_w if ss_tot_w > 0 else 0.0

    # ---- cluster-robust variance ----
    clusters = df[cluster_col].unique()
    k = len(x_cols)
    meat = np.zeros((k, k))

    for c in clusters:
        mask = df[cluster_col] == c
        Xc_dm = X_dm[mask]
        ec = resid[mask]
        score = Xc_dm.T @ ec          # sum_i x_i * e_i  for this cluster
        meat += np.outer(score, score)

    G = len(clusters)
    df_adj = (G / (G - 1)) * ((n_obs - 1) / max(n_obs - k, 1))
    var = XtX_inv @ meat @ XtX_inv * df_adj
    se = np.sqrt(np.diag(var))
    t_stats = beta / se

    # two-tailed normal-approximation p-values
    p_values = []
    for t in t_stats:
        # p = 2 * (1 - Φ(|t|)) = 1 - erf(|t|/sqrt(2))
        p = 1.0 - math.erf(abs(t) / math.sqrt(2))
        p_values.append(p)
    p_values = np.array(p_values)

    return {
        "coef": dict(zip(x_cols, beta)),
        "se": dict(zip(x_cols, se)),
        "t": dict(zip(x_cols, t_stats)),
        "p": dict(zip(x_cols, p_values)),
        "r2_overall": r2_overall,
        "r2_within": r2_within,
        "n_obs": n_obs,
        "clusters": G,
    }


def format_results(result, label=""):
    """Pretty-print a regression result."""
    lines = ["=" * 60, f"  {label}", "=" * 60]
    lines.append(f"  {'Variable':<28} {'Coef':>10} {'SE':>10} {'t':>8} {'p':>8} {'Sig'}")
    lines.append(f"  {'-'*28} {'-'*10} {'-'*10} {'-'*8} {'-'*8} {'-'*3}")
    for v in result["coef"]:
        c, s, t, p = result["coef"][v], result["se"][v], result["t"][v], result["p"][v]
        sig = "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""
        lines.append(f"  {v:<28} {c:10.4f} {s:10.4f} {t:8.3f} {p:8.4f} {sig}")
    lines.append(f"  N={result['n_obs']}, Clusters={result['clusters']}, "
                 f"R²(overall)={result['r2_overall']:.4f}, R²(within)={result['r2_within']:.4f}")
    return "\n".join(lines)
