"""
PROJECT 4 - Cross-sell / upsell: add-on propensity models + next-best-offer list.

Run:  python 04_cross_sell/cross_sell_pipeline.py     (run project 1 first for the churn-aware flag)
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from common import PROCESSED, SQL_DIR, get_conn, run_sql_file, save, ensure_dirs
from viz import PALETTE, savefig, style

PRODUCTS = {"Advanced Analytics": 1499, "Security Suite": 999, "Workflow Automation": 1999,
            "API Access": 799, "Priority Support": 2499}
CATEGORICAL = ["company_size", "plan", "industry", "contract_type"]
NUMERIC = ["log_seats", "logins_per_seat", "feature_adoption_score", "support_tickets_90d", "nps_score",
           "api_calls_30d", "report_exports_30d", "manual_workflow_runs_30d", "compliance_requests_90d"]


def pipe():
    num = Pipeline([("i", SimpleImputer(strategy="median")), ("s", StandardScaler())])
    pre = ColumnTransformer([("n", num, NUMERIC + ["own_other"]), ("c", OneHotEncoder(handle_unknown="ignore", drop="first"), CATEGORICAL)])
    return Pipeline([("p", pre), ("m", LogisticRegression(max_iter=3000, C=0.5))])


def main():
    ensure_dirs(); style()
    con = get_conn()
    df = pd.read_sql_query("SELECT * FROM v_customer", con)
    own = pd.read_sql_query("SELECT customer_id, product FROM addons", con)
    for p in PRODUCTS:
        df[f"has_{p}"] = df.customer_id.isin(own[own["product"] == p].customer_id).astype(int)
    df["log_seats"] = np.log1p(df.seats)
    df["logins_per_seat"] = df.logins_30d / df.seats

    skf = StratifiedKFold(5, shuffle=True, random_state=11)
    metrics, scored = [], df[["customer_id"]].copy()
    for p in PRODUCTS:
        d = df.copy()
        d["own_other"] = d[[f"has_{q}" for q in PRODUCTS if q != p]].sum(axis=1)   # basket signal, target excluded
        y = d[f"has_{p}"].values
        X = d[NUMERIC + ["own_other"] + CATEGORICAL]
        oof = cross_val_predict(pipe(), X, y, cv=skf, method="predict_proba")[:, 1]
        scored[p] = oof
        k = len(y) // 10; top = np.argsort(-oof)[:k]
        metrics.append({"product": p, "attach_rate_pct": round(y.mean() * 100, 1), "roc_auc": round(roc_auc_score(y, oof), 3),
                        "top_decile_lift": round(y[top].mean() / y.mean(), 2)})
    metrics = pd.DataFrame(metrics); save(metrics, "crosssell_model_metrics"); print(metrics.to_string(index=False))

    # ---- next-best-offer for ACTIVE customers who do not yet own the product
    long = scored.melt("customer_id", var_name="product", value_name="propensity")
    long = long.merge(own.assign(owned=1), on=["customer_id", "product"], how="left")
    long = long[long.owned.isna()].drop(columns="owned")
    long["monthly_price"] = long["product"].map(PRODUCTS)
    long["expected_annual_value_inr"] = long.propensity * long.monthly_price * 12
    act = df[df.is_churned == 0][["customer_id", "company_size", "plan", "industry", "acquisition_channel", "current_mrr", "n_addons"]]
    long = long.merge(act, on="customer_id")
    churn_path = PROCESSED / "churn_scores.csv"
    if churn_path.exists():
        cs = pd.read_csv(churn_path)[["customer_id", "churn_probability", "risk_tier"]]
        long = long.merge(cs, on="customer_id", how="left")
    else:
        long["churn_probability"], long["risk_tier"] = np.nan, "n/a"
    long["propensity"] = long.propensity.round(4)
    long["expected_annual_value_inr"] = long.expected_annual_value_inr.round(0)
    save(long.sort_values("expected_annual_value_inr", ascending=False), "crosssell_scores_long")

    nbo = long.sort_values("expected_annual_value_inr", ascending=False).drop_duplicates("customer_id")
    nbo["play"] = np.where(nbo.risk_tier == "High", "Retention call first, then soft-pitch",
                           np.where(nbo.propensity >= 0.5, "Sales-ready: pitch now", "Nurture: in-app prompt / email"))
    save(nbo, "crosssell_next_best_offer")
    top200 = nbo.head(200)
    print(f"Top-200 NBO list: expected annual value = ₹{top200.expected_annual_value_inr.sum()/1e5:.1f} L; "
          f"avg propensity {top200.propensity.mean():.2f}")

    sql = run_sql_file(SQL_DIR / "04_cross_sell.sql", con)
    for k, v in sql.items():
        save(v, f"crosssell_sql_{k}")

    # ---- charts
    fig, ax = plt.subplots()
    ax.bar(metrics["product"], metrics.roc_auc, color=PALETTE["teal"]); ax.set_ylim(0.5, 0.9)
    ax.set_title("Propensity model quality (cross-validated ROC-AUC)"); ax.tick_params(axis="x", rotation=15)
    savefig(fig, "04_propensity_auc")

    fig, ax = plt.subplots()
    b = sql["basket_pairs"].sort_values("lift", ascending=False).iloc[::2].head(6)
    ax.barh((b.if_has + " -> " + b.then_likely_buys)[::-1], b.lift[::-1], color=PALETTE["navy"])
    ax.axvline(1, color=PALETTE["grey"], ls="--"); ax.set_title("Add-on pairs bought together (lift > 1)")
    savefig(fig, "04_basket_lift")

    fig, ax = plt.subplots()
    s = sql["addon_stickiness"]
    ax.bar(s.n_addons.astype(str), s.churn_pct, color=PALETTE["amber"])
    ax.set_title("More add-ons = lower churn"); ax.set_xlabel("Number of add-ons"); ax.set_ylabel("Churn %")
    savefig(fig, "04_addons_vs_churn")

    fig, ax = plt.subplots()
    v = nbo.groupby("product").expected_annual_value_inr.sum() / 1e5
    ax.bar(v.index, v.values, color=PALETTE["teal"]); ax.tick_params(axis="x", rotation=15)
    ax.set_title("Expected annual add-on revenue if every NBO is pitched (₹ Lakh)")
    savefig(fig, "04_nbo_value_by_product")
    print("done")


if __name__ == "__main__":
    main()
