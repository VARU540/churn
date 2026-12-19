"""
PROJECT 1 - Customer churn prediction + early-warning list.

Run:  python 01_churn_prediction/churn_pipeline.py
Outputs (data/processed): churn_scores.csv, churn_model_metrics.csv, churn_feature_importance.csv,
                          churn_sql_*.csv ; model -> models/churn_model.joblib ; charts -> reports/figures
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import json
import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from common import PROCESSED, ROOT, SQL_DIR, get_conn, run_sql_file, save, ensure_dirs
from viz import PALETTE, savefig, style

CATEGORICAL = ["company_size", "plan", "contract_type", "acquisition_channel", "industry"]
NUMERIC = ["log_seats", "discount_pct", "logins_per_seat", "feature_adoption_score", "support_tickets_90d",
           "nps_score", "nps_missing", "late_payments_12m", "days_since_last_login", "n_addons"]
FRIENDLY = {
    "log_seats": "account size", "discount_pct": "discount level", "logins_per_seat": "low logins per seat",
    "feature_adoption_score": "low feature adoption", "support_tickets_90d": "many support tickets",
    "nps_score": "low NPS", "nps_missing": "no NPS response", "late_payments_12m": "late payments",
    "days_since_last_login": "long time since last login", "n_addons": "few add-ons",
}
ACTIONS = {
    "low feature adoption": "CSM-led onboarding / feature workshop",
    "low logins per seat": "Re-activation campaign + admin training",
    "long time since last login": "Executive check-in call",
    "many support tickets": "Escalate open tickets to support lead",
    "late payments": "Finance + AM call on billing friction",
    "low NPS": "Voice-of-customer follow-up call",
    "few add-ons": "Value review; trial a sticky add-on",
}


def load() -> pd.DataFrame:
    df = pd.read_sql_query("SELECT * FROM v_customer", get_conn())
    df["log_seats"] = np.log1p(df.seats)
    df["logins_per_seat"] = df.logins_30d / df.seats
    df["nps_missing"] = df.nps_score.isna().astype(int)
    return df


def build_preprocessor():
    num = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())])
    cat = OneHotEncoder(handle_unknown="ignore", drop="first", sparse_output=False)
    return ColumnTransformer([("num", num, NUMERIC), ("cat", cat, CATEGORICAL)])


def top_decile_lift(y, p):
    k = max(1, len(y) // 10)
    idx = np.argsort(-p)[:k]
    return y[idx].mean() / y.mean(), y[idx].sum() / y.sum()


def main():
    ensure_dirs(); style()
    df = load()
    X, y = df[NUMERIC + CATEGORICAL], df.is_churned.values
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, stratify=y, random_state=7)

    models = {
        "Logistic Regression": Pipeline([("prep", build_preprocessor()),
                                          ("clf", LogisticRegression(max_iter=2000, C=0.5))]),
        "Gradient Boosting": Pipeline([("prep", build_preprocessor()),
                                        ("clf", HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06,
                                                                               max_iter=250, random_state=7))]),
    }
    rows, probs = [], {}
    for name, m in models.items():
        m.fit(X_tr, y_tr)
        p = m.predict_proba(X_te)[:, 1]
        probs[name] = p
        lift, cap = top_decile_lift(y_te, p)
        rows.append({"model": name, "roc_auc": roc_auc_score(y_te, p),
                     "pr_auc": average_precision_score(y_te, p),
                     "top_decile_lift": lift, "churners_captured_in_top_decile": cap})
    metrics = pd.DataFrame(rows).round(3)
    # baseline: the simple rule from sql/01_churn.sql
    rule = ((df.loc[X_te.index, "feature_adoption_score"] < 40) & (df.loc[X_te.index, "days_since_last_login"] > 14)) | \
           ((df.loc[X_te.index, "support_tickets_90d"] >= 6) & (df.loc[X_te.index, "late_payments_12m"] >= 1))
    metrics.loc[len(metrics)] = ["Rule-of-thumb baseline", roc_auc_score(y_te, rule.astype(int)),
                                 average_precision_score(y_te, rule.astype(int)),
                                 y_te[rule.values].mean() / y_te.mean() if rule.sum() else np.nan,
                                 y_te[rule.values].sum() / y_te.sum()]
    metrics = metrics.round(3)
    save(metrics, "churn_model_metrics")
    print(metrics.to_string(index=False))

    best_name = metrics.iloc[:2].sort_values("roc_auc", ascending=False).model.iloc[0]
    print("Best model:", best_name)

    # ---- explainability: permutation importance + logistic contributions
    best = models[best_name]
    pi = permutation_importance(best, X_te, y_te, scoring="roc_auc", n_repeats=8, random_state=7)
    imp = pd.DataFrame({"feature": NUMERIC + CATEGORICAL, "importance": pi.importances_mean,
                        "std": pi.importances_std}).sort_values("importance", ascending=False)
    save(imp.round(4), "churn_feature_importance")

    # ---- out-of-fold scores for every customer (no customer is scored by a model that saw its label)
    skf = StratifiedKFold(5, shuffle=True, random_state=7)
    oof = cross_val_predict(models[best_name], X, y, cv=skf, method="predict_proba")[:, 1]
    df["churn_probability"] = oof

    # ---- per-customer reasons from the (interpretable) logistic model
    lr = models["Logistic Regression"].fit(X, y)
    prep, clf = lr.named_steps["prep"], lr.named_steps["clf"]
    Z = prep.transform(X)
    names = prep.get_feature_names_out()
    contrib = Z * clf.coef_[0]
    num_idx = [i for i, n in enumerate(names) if n.startswith("num__")]
    reasons, actions = [], []
    for i in range(len(df)):
        c = [(names[j].replace("num__", ""), contrib[i, j]) for j in num_idx]
        c = [t for t in sorted(c, key=lambda t: -t[1]) if t[1] > 0.05 and t[0] not in ("log_seats", "discount_pct", "nps_missing")][:3]
        labels = [FRIENDLY[n] for n, _ in c]
        reasons.append(", ".join(labels) if labels else "general risk profile")
        actions.append(next((ACTIONS[l] for l in labels if l in ACTIONS), "Account review with CSM"))
    df["top_risk_drivers"], df["recommended_action"] = reasons, actions

    active = df[df.is_churned == 0].copy()
    q90, q70 = active.churn_probability.quantile([.90, .70])
    active["risk_tier"] = np.where(active.churn_probability >= q90, "High",
                                   np.where(active.churn_probability >= q70, "Medium", "Low"))
    active["arr_at_risk_inr"] = (active.current_mrr * 12 * active.churn_probability).round(0)
    cols = ["customer_id", "company_size", "plan", "contract_type", "acquisition_channel", "industry",
            "current_mrr", "feature_adoption_score", "support_tickets_90d", "late_payments_12m",
            "days_since_last_login", "churn_probability", "risk_tier", "arr_at_risk_inr",
            "top_risk_drivers", "recommended_action"]
    scores = active[cols].sort_values("arr_at_risk_inr", ascending=False)
    scores["churn_probability"] = scores.churn_probability.round(4)
    save(scores, "churn_scores")

    # ---- business impact of an intervention playbook
    SAVE_RATE, COST = 0.25, 5_000     # assumptions: CSM saves 25% of contacted at-risk accounts, ₹5k per contact
    top = scores.head(200)
    impact = {
        "accounts_contacted": int(len(top)),
        "arr_at_risk_in_list_inr": float(top.arr_at_risk_inr.sum()),
        "expected_arr_saved_inr": float(top.arr_at_risk_inr.sum() * SAVE_RATE),
        "campaign_cost_inr": float(len(top) * COST),
        "assumed_save_rate": SAVE_RATE, "assumed_cost_per_account_inr": COST,
        "best_model": best_name,
        "total_active_arr_inr": float(active.current_mrr.sum() * 12),
        "high_risk_accounts": int((active.risk_tier == "High").sum()),
        "high_risk_arr_inr": float(active.loc[active.risk_tier == "High", "current_mrr"].sum() * 12),
    }
    (PROCESSED / "churn_business_impact.json").write_text(json.dumps(impact, indent=2))
    print(json.dumps(impact, indent=2))

    # ---- SQL outputs reused by Power BI
    for k, v in run_sql_file(SQL_DIR / "01_churn.sql").items():
        save(v, f"churn_sql_{k}")

    # ---- charts
    fig, ax = plt.subplots()
    for name, p in probs.items():
        fpr, tpr, _ = roc_curve(y_te, p)
        ax.plot(fpr, tpr, label=f"{name} (AUC {roc_auc_score(y_te, p):.2f})",
                color=PALETTE["navy"] if "Gradient" in name else PALETTE["teal"], lw=2)
    ax.plot([0, 1], [0, 1], "--", color=PALETTE["grey"]); ax.legend(); ax.set_title("ROC curve (hold-out test set)")
    ax.set_xlabel("False positive rate"); ax.set_ylabel("True positive rate")
    savefig(fig, "01_churn_roc")

    fig, ax = plt.subplots()
    top_imp = imp.head(10).iloc[::-1]
    ax.barh(top_imp.feature, top_imp.importance, color=PALETTE["navy"])
    ax.set_title("What drives churn? (permutation importance, drop in AUC)")
    savefig(fig, "01_churn_feature_importance")

    sql = run_sql_file(SQL_DIR / "01_churn.sql")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    t = sql["churn_by_contract"]; axes[0].bar(t.contract_type, t.churn_pct, color=PALETTE["amber"]); axes[0].set_title("Churn % by contract type")
    t = sql["churn_by_engagement_band"]; axes[1].bar(t.adoption_band.str[3:], t.churn_pct, color=PALETTE["red"]); axes[1].set_title("Churn % by feature adoption")
    axes[1].tick_params(axis="x", rotation=15)
    savefig(fig, "01_churn_drivers")

    fig, ax = plt.subplots()
    tier = active.groupby("risk_tier").current_mrr.sum().reindex(["High", "Medium", "Low"]) * 12
    ax.bar(tier.index, tier.values / 1e7, color=[PALETTE["red"], PALETTE["amber"], PALETTE["teal"]])
    ax.set_title("Active ARR by risk tier (₹ Cr)"); ax.set_ylabel("₹ Cr")
    savefig(fig, "01_churn_arr_by_tier")

    joblib.dump(models[best_name].fit(X, y), ROOT / "models" / "churn_model.joblib")
    print("saved model + outputs")


if __name__ == "__main__":
    main()
