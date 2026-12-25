"""
Pure-Python panel regression with entity fixed effects and one-way or two-way
cluster-robust standard errors.  Replaces Stata's
reghdfe …, absorb(coc) vce(cluster coc year) keepsingletons when Stata is not
available (and vce(cluster state year) for the state-level robustness check).

The within-transformation (entity-demeaning) is used to absorb fixed effects.
Overall R² is computed by adding the estimated fixed effects back to the
predicted values.

Two-way clustering uses the Cameron–Gelbach–Miller inclusion–exclusion VCE
(M = M1 + M2 − M12), Stata reghdfe's small-sample adjustment
q = ((N−1)/(N−k−1)) · (Gmin/(Gmin−1)), eigenvalue-based positive-semidefinite
correction, and Student-t p-values with df = Gmin − 1.  This mirrors reghdfe's
internal standardization and PSD adjustment so Python and Stata produce the
same standard errors and significance stars.
"""
import math
import numpy as np
import pandas as pd


def _betacf(a, b, x):
    """Continued fraction for incomplete beta (Numerical Recipes)."""
    MAXIT = 200
    EPS = 3e-14
    FPMIN = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


def _betainc(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_two_tail_pvalue(t, df):
    """Two-tailed Student-t p-value P(|T_df| >= |t|), stdlib math only."""
    if df <= 0:
        return float("nan")
    if math.isnan(t):
        return float("nan")
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return min(max(_betainc(0.5 * df, 0.5, x), 0.0), 1.0)


def _compute_stdevs(A):
    """Column standard deviations (N−1 denominator, floor 1e-3), matching reghdfe."""
    n = A.shape[0]
    sd = np.sqrt((np.sum(A * A, axis=0) - np.sum(A, axis=0) ** 2 / n) / (n - 1))
    return np.maximum(sd, 1e-3)


def _meat_from_scores(Xmat, u, group_values):
    """Cluster meat sum_c s_c' s_c where s_c = [sum_c X*e , sum_c e] (K+1 columns)."""
    n, k = Xmat.shape
    scores = np.column_stack([Xmat * u[:, None], u])
    cols = [f"_s{j}" for j in range(k + 1)]
    tmp = pd.DataFrame(scores, columns=cols)
    tmp["_cluster"] = group_values
    sums = tmp.groupby("_cluster")[cols].sum().values
    return sums.T @ sums, sums.shape[0]


def _fix_psd(V, report_constant=True):
    """Zero negative eigenvalues; also clip K×K block when augmented, like reghdfe.

    Returns (V_psd, adjusted_flag).
    """
    V = (V + V.T) / 2.0
    V_backup = V[: V.shape[0] - 1, : V.shape[0] - 1].copy() if report_constant else None
    eigvals, eigvecs = np.linalg.eigh(V)
    needed = bool(eigvals.min() < 0.0)
    if needed:
        V = (eigvecs * np.maximum(eigvals, 0.0)) @ eigvecs.T
        if report_constant:
            Vb, _ = _fix_psd(V_backup, report_constant=False)
            V[: V.shape[0] - 1, : V.shape[0] - 1] = Vb
    return V, needed


def panel_fe_clustered(df, y_col, x_cols, entity_col, cluster_col=None, cluster_col2=None):
    """
    Entity fixed-effects OLS with one-way or two-way cluster-robust SEs.

    Parameters
    ----------
    df : pandas.DataFrame
    y_col : str
    x_cols : list[str]
    entity_col : str
        Column identifying the panel entity (fixed effects absorbed here).
    cluster_col : str or list[str], optional
        Column used for clustering. Defaults to *entity_col*.
        A list of two columns may be passed instead of cluster_col + cluster_col2.
    cluster_col2 : str, optional
        Second clustering column for two-way clustering (e.g. 'year').
        When omitted, one-way clustering is used (mirrors vce(cluster coc)).
        When provided, two-way clustering is used (mirrors vce(cluster coc year)).

    Returns
    -------
    dict with keys:
        coef, se, t, p : dict mapping variable name → float
        r2_overall, r2_within : float
        n_obs : int
        clusters : int  (min cluster count for two-way; number of clusters for one-way)
        clusters_1, clusters_2 : int (clusters_2 is None for one-way)
        df_r : float  (degrees of freedom for t distribution = clusters − 1)
        cluster_cols : list[str]
        psd_adjusted : bool (True if multiway VCV needed Cameron–Gelbach–Miller eigenvalue fix)
    """
    if cluster_col is None:
        cluster_col = entity_col
    if isinstance(cluster_col, (list, tuple)):
        if cluster_col2 is not None or len(cluster_col) != 2:
            raise ValueError("Pass either cluster_col=[c1, c2] or cluster_col + cluster_col2.")
        cluster_col, cluster_col2 = cluster_col[0], cluster_col[1]

    cluster_cols = [cluster_col] + ([cluster_col2] if cluster_col2 is not None else [])
    need_cols = [y_col] + list(x_cols) + [entity_col] + cluster_cols
    df = df.dropna(subset=need_cols).copy()

    n_obs = len(df)
    k = len(x_cols)

    # --- within transformation (absorb entity fixed effects) ---
    for col in [y_col] + list(x_cols):
        df[f"{col}_dm"] = df[col] - df.groupby(entity_col)[col].transform("mean")

    y_dm = df[f"{y_col}_dm"].values.astype(float)
    X_dm = df[[f"{c}_dm" for c in x_cols]].values.astype(float)

    XtX_inv = np.linalg.inv(X_dm.T @ X_dm)
    beta = XtX_inv @ (X_dm.T @ y_dm)

    # ---- R² (computed on original scale) ----
    group_y = df.groupby(entity_col)[y_col].transform("mean").values.astype(float)
    group_X = df.groupby(entity_col)[list(x_cols)].transform("mean").values.astype(float)
    fe = group_y - group_X @ beta
    yhat = df[list(x_cols)].values.astype(float) @ beta + fe
    resid_level = df[y_col].values.astype(float) - yhat
    r2_overall = 1.0 - np.sum(resid_level ** 2) / np.sum((df[y_col].values - df[y_col].mean()) ** 2)
    r2_within = 1.0 - np.sum((y_dm - X_dm @ beta) ** 2) / np.sum(y_dm ** 2)

    # ---- cluster-robust variance matching Stata reghdfe ----
    # Standardize original y and X first (reghdfe scales before partial-out & VCE).
    all_data = np.column_stack([df[y_col].values.astype(float), df[list(x_cols)].values.astype(float)])
    stdevs = _compute_stdevs(all_data)
    stdev_y = stdevs[0]
    stdev_x = stdevs[1:]
    data_std = all_data / stdevs
    y_std, X_std = data_std[:, 0], data_std[:, 1:]
    means_x = data_std.mean(axis=0)[1:]

    # Partial out entity FE on standardized variables (equivalent to X_dm / stdev_x).
    ydm_std = y_std - pd.Series(y_std).groupby(df[entity_col].values).transform("mean").values
    Xdm_std = X_std - pd.DataFrame(X_std).groupby(df[entity_col].values).transform("mean").values
    XtX_inv_std = np.linalg.inv(Xdm_std.T @ Xdm_std)
    b_std = XtX_inv_std @ (Xdm_std.T @ ydm_std)
    u_std = ydm_std - Xdm_std @ b_std

    X_vce = Xdm_std + means_x
    inv_aug = np.zeros((k + 1, k + 1))
    inv_aug[:k, :k] = XtX_inv_std
    side = -(means_x @ XtX_inv_std)
    inv_aug[:k, k] = side.T
    inv_aug[k, :k] = side
    inv_aug[k, k] = 1.0 / n_obs + float(means_x @ XtX_inv_std @ means_x)

    if cluster_col2 is None:
        M, g1 = _meat_from_scores(X_vce, u_std, df[cluster_col].values)
        g2 = None
        g_min = g1
        vce_label = f"{cluster_col} (one-way)"
    else:
        M1, g1 = _meat_from_scores(X_vce, u_std, df[cluster_col].values)
        M2, g2 = _meat_from_scores(X_vce, u_std, df[cluster_col2].values)
        inter = df[cluster_col].astype(str) + "\x1f" + df[cluster_col2].astype(str)
        M12, _ = _meat_from_scores(X_vce, u_std, inter.values)
        M = M1 + M2 - M12
        g_min = min(g1, g2)
        vce_label = f"{cluster_col} and {cluster_col2} (two-way)"

    q = ((n_obs - 1.0) / (n_obs - k - 1.0)) * (g_min / (g_min - 1.0))
    V_aug = inv_aug @ M @ inv_aug * q
    V_aug, psd_adjusted = _fix_psd(V_aug, report_constant=True)
    V_std_k = V_aug[:k, :k]
    scale_x = stdev_x / stdev_y
    V_real = V_std_k / np.outer(scale_x, scale_x)
    diag_V = np.maximum(np.diag(V_real), 0.0)
    se = np.sqrt(diag_V)
    beta_real = b_std / scale_x
    t_stats = np.divide(beta_real, se, out=np.full_like(beta_real, np.nan), where=se > 0)

    df_r = float(g_min - 1)
    p_values = np.array([t_two_tail_pvalue(float(t), df_r) for t in t_stats])

    return {
        "coef": dict(zip(x_cols, beta_real)),
        "se": dict(zip(x_cols, se)),
        "t": dict(zip(x_cols, t_stats)),
        "p": dict(zip(x_cols, p_values)),
        "r2_overall": r2_overall,
        "r2_within": r2_within,
        "n_obs": n_obs,
        "clusters": g_min,
        "clusters_1": g1,
        "clusters_2": g2,
        "df_r": df_r,
        "cluster_cols": cluster_cols,
        "vce_label": vce_label,
        "psd_adjusted": psd_adjusted,
    }


def format_results(result, label=""):
    """Pretty-print a regression result."""
    lines = ["=" * 72, f"  {label}", "=" * 72]
    lines.append(f"  Clustered SEs: {result.get('vce_label', ', '.join(result['cluster_cols']))}")
    lines.append(f"  {'Variable':<28} {'Coef':>12} {'SE':>12} {'t':>9} {'p':>8} {'Sig'}")
    lines.append(f"  {'-'*28} {'-'*12} {'-'*12} {'-'*9} {'-'*8} {'-'*3}")
    for v in result["coef"]:
        c, s, t, p = result["coef"][v], result["se"][v], result["t"][v], result["p"][v]
        sig = "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""
        # Print small-magnitude coefficients (income, median rent) with more precision
        c_str = f"{c:12.6f}" if abs(c) < 0.001 else f"{c:12.4f}"
        s_str = f"{s:12.6f}" if abs(s) < 0.001 else f"{s:12.4f}"
        lines.append(f"  {v:<28} {c_str} {s_str} {t:9.3f} {p:8.4f} {sig}")
    clus_str = (f"{result['clusters_1']} & {result['clusters_2']}"
                if result.get("clusters_2") is not None else str(result["clusters_1"]))
    lines.append(f"  N={result['n_obs']}, Clusters={clus_str} (df={result['df_r']:.0f}), "
                 f"R²(overall)={result['r2_overall']:.4f}, R²(within)={result['r2_within']:.4f}")
    return "\n".join(lines)
