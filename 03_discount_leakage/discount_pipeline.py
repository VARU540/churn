"""
PROJECT 3 - Pricing & discount leakage.

Run:  python 03_discount_leakage/discount_pipeline.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import statsmodels.formula.api as smf

from common import POLICY_DISCOUNT_CAP, SQL_DIR, get_conn, run_sql_file, save, ensure_dirs
from viz import PALETTE, savefig, style, inr_cr


def effects(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    cap = POLICY_DISCOUNT_CAP
    df["disc_to_cap"] = np.minimum(df.discount_pct, cap)          # slope inside policy
    df["disc_above_cap"] = np.maximum(df.discount_pct - cap, 0)   # extra slope beyond policy
    df["log_seats"] = np.log(df.seats)
    ctrl = "C(company_size) + C(plan) + C(acquisition_channel) + C(contract_type) + feature_adoption_score + support_tickets_90d"
    churn = smf.logit(f"is_churned ~ disc_to_cap + disc_above_cap + {ctrl}", df).fit(disp=0)
    seats = smf.ols(f"log_seats ~ disc_to_cap + disc_above_cap + C(company_size) + C(plan)", df).fit()
    rows = []
    for term in ["disc_to_cap", "disc_above_cap"]:
        rows.append({"outcome": "Churn (odds change per +1pt discount)", "term": term,
                     "effect_pct": (np.exp(churn.params[term]) - 1) * 100, "p_value": churn.pvalues[term]})
        rows.append({"outcome": "Deal size / seats (change per +1pt discount)", "term": term,
                     "effect_pct": (np.exp(seats.params[term]) - 1) * 100, "p_value": seats.pvalues[term]})
    out = pd.DataFrame(rows)
    out["term"] = out.term.map({"disc_to_cap": f"Discount 0-{cap}%", "disc_above_cap": f"Each point ABOVE {cap}%"})
    out["significant"] = np.where(out.p_value < 0.05, "Yes", "No")
    return out.round(4)


def repricing_scenarios(df: pd.DataFrame) -> pd.DataFrame:
    """If we cap discounts at X% on renewals, what do we gain vs lose if some accounts walk?"""
    act = df[df.is_churned == 0]
    rows = []
    for cap in (20, 25, 30):
        over = act[act.discount_pct > cap]
        gain = ((over.discount_pct - cap) / 100 * over.list_mrr).sum() * 12
        base_rev = over.subscription_mrr.sum() * 12
        for loss in (0.10, 0.25, 0.40):
            net = (1 - loss) * gain - loss * base_rev
            rows.append({"policy_cap_pct": cap, "accounts_affected": len(over), "gross_recapture_inr": gain,
                         "assumed_accounts_lost_pct": int(loss * 100), "net_annual_gain_inr": net})
        be = gain / (gain + base_rev)
        rows[-1]["break_even_loss_pct"] = rows[-2]["break_even_loss_pct"] = rows[-3]["break_even_loss_pct"] = round(be * 100, 1)
    return pd.DataFrame(rows).round(0)


def main():
    ensure_dirs(); style()
    con = get_conn()
    df = pd.read_sql_query("SELECT * FROM v_customer", con)
    sql = run_sql_file(SQL_DIR / "03_discount_leakage.sql", con)
    for k, v in sql.items():
        save(v, f"discount_{k}")

    eff = effects(df); save(eff, "discount_effects"); print(eff.to_string(index=False))
    scen = repricing_scenarios(df); save(scen, "discount_repricing_scenarios"); print(scen.to_string(index=False))

    act = df[df.is_churned == 0]
    list_arr = act.list_mrr.sum() * 12
    within = (np.minimum(act.discount_pct, POLICY_DISCOUNT_CAP) / 100 * act.list_mrr).sum() * 12
    leak = ((act.discount_pct - POLICY_DISCOUNT_CAP).clip(lower=0) / 100 * act.list_mrr).sum() * 12
    net = act.subscription_mrr.sum() * 12
    wf = pd.DataFrame({"step": ["List-price ARR", "Discount within policy (<=15%)", "Discount ABOVE policy (leakage)", "Net ARR billed"],
                       "value_inr": [list_arr, -within, -leak, net]})
    save(wf.round(0), "discount_waterfall"); print(wf.to_string(index=False))

    # ---- charts
    fig, ax = plt.subplots()
    ax.bar(wf.step, wf.value_inr.abs() / 1e7, color=[PALETTE["navy"], PALETTE["amber"], PALETTE["red"], PALETTE["teal"]])
    ax.set_title("From list price to billed revenue (active accounts, ₹ Cr / year)"); ax.tick_params(axis="x", rotation=12)
    savefig(fig, "03_discount_waterfall")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    b = df.groupby(["company_size", "discount_band"]).agg(churn=("is_churned", "mean"), n=("is_churned", "size")).reset_index()
    order = ["0-5%", "6-10%", "11-15%", "16-20%", "21-25%", "26-30%", "31%+"]
    mid = b[(b.company_size == "Mid-Market")].set_index("discount_band").reindex(order)
    smb = b[(b.company_size == "SMB")].set_index("discount_band").reindex(order)
    axes[0].plot(order, smb.churn * 100, marker="o", color=PALETTE["red"], label="SMB")
    axes[0].plot(order, mid.churn * 100, marker="o", color=PALETTE["navy"], label="Mid-Market")
    axes[0].set_title("Churn % by discount band (like-for-like)"); axes[0].legend(); axes[0].tick_params(axis="x", rotation=30)
    lk = sql["leakage_by_channel"]
    axes[1].barh(lk.channel[::-1], lk.annual_leakage_inr[::-1] / 1e7, color=PALETTE["red"])
    axes[1].set_title("Annual leakage by channel (₹ Cr)")
    savefig(fig, "03_discount_effects_and_leakage")

    fig, ax = plt.subplots()
    ap = sql["leakage_by_approver"]
    ax.bar(ap.approver, ap.annual_leakage_inr / 1e7, color=PALETTE["amber"])
    ax.set_title("Leakage by approval level (₹ Cr / year)")
    savefig(fig, "03_leakage_by_approver")
    print("done")


if __name__ == "__main__":
    main()
