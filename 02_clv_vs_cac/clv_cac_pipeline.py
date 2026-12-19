"""
PROJECT 2 - CLV vs CAC by acquisition channel + budget reallocation scenario.

Run:  python 02_clv_vs_cac/clv_cac_pipeline.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from common import GROSS_MARGIN, SQL_DIR, get_conn, run_sql_file, save, ensure_dirs
from viz import PALETTE, savefig, style, inr_lakh

ELASTICITY = 0.6          # assumption: +10% budget -> +6% customers (diminishing returns)
SHIFT_FROM = ["LinkedIn Ads"]
SHIFT_TO = ["Referral", "Partner Channel", "Organic Search", "Events & Webinars"]
MAX_INCREASE = 0.6       # a destination channel can absorb at most +60% budget
SHIFT_PCT = 0.5           # move 50% of the weak channel's budget


def cohort_payback_curves(con) -> pd.DataFrame:
    """Average cumulative gross margin per acquired customer, by channel and months since signup."""
    cust = pd.read_sql_query("SELECT customer_id, acquisition_channel AS channel, signup_date FROM customers", con,
                             parse_dates=["signup_date"])
    rev = pd.read_sql_query("SELECT customer_id, month, total_mrr FROM monthly_revenue", con, parse_dates=["month"])
    cust["sm"] = cust.signup_date.dt.to_period("M")
    rev = rev.merge(cust[["customer_id", "sm", "channel"]], on="customer_id")
    rev["k"] = (rev.month.dt.to_period("M") - rev.sm).apply(lambda x: x.n)
    cust["age"] = (pd.Period("2026-11", "M") - cust.sm).apply(lambda x: x.n)
    piv = rev.pivot_table(index="customer_id", columns="k", values="total_mrr", aggfunc="sum", fill_value=0)
    piv = piv.reindex(columns=range(0, 37), fill_value=0).cumsum(axis=1) * GROSS_MARGIN
    piv = piv.join(cust.set_index("customer_id")[["channel", "age"]])
    out = []
    for k in range(0, 37):
        sub = piv[piv.age >= k]
        g = sub.groupby("channel")[k].mean()
        n = sub.groupby("channel").size()
        out.append(pd.DataFrame({"channel": g.index, "months_since_signup": k,
                                 "cum_gross_margin_per_customer": g.values, "customers_observed": n.values}))
    return pd.concat(out, ignore_index=True)


def reallocation(unit: pd.DataFrame, trend: pd.DataFrame) -> pd.DataFrame:
    t = trend.copy(); t["month"] = pd.to_datetime(t.month)
    t = t[t.month > t.month.max() - pd.DateOffset(months=12)]
    base = t.groupby("channel").agg(budget=("spend_inr", "sum"), customers=("new_customers", "sum"))
    base = base.join(unit.set_index("channel")[["clv", "cac"]])
    base["budget"] = base.budget.astype(float)
    new_budget = base.budget.copy()
    pool = sum(base.loc[ch, "budget"] * SHIFT_PCT for ch in SHIFT_FROM)
    weights = base.loc[SHIFT_TO, "clv"] / base.loc[SHIFT_TO, "cac"]
    # a channel cannot absorb unlimited money: cap each destination at +MAX_INCREASE of its current budget
    moved_total = 0.0
    for ch in SHIFT_TO:
        add = min(pool * weights[ch] / weights.sum(), base.loc[ch, "budget"] * MAX_INCREASE)
        new_budget[ch] += add; moved_total += add
    for ch in SHIFT_FROM:   # only the money that found a home is actually moved
        new_budget[ch] -= moved_total * base.loc[ch, "budget"] / base.loc[SHIFT_FROM, "budget"].sum()
    base["new_budget"] = new_budget
    base["new_customers"] = base.customers * (base.new_budget / base.budget) ** ELASTICITY
    base["value_before"] = base.customers * base.clv
    base["value_after"] = base.new_customers * base.clv
    base["delta_value"] = base.value_after - base.value_before
    return base.reset_index().round(1)


def main():
    ensure_dirs(); style()
    con = get_conn()
    sql = run_sql_file(SQL_DIR / "02_clv_cac.sql", con)
    for k, v in sql.items():
        save(v, f"clvcac_{k}")
    unit = sql["channel_unit_economics"]
    print(unit.to_string(index=False))

    curves = cohort_payback_curves(con)
    save(curves.round(0), "clvcac_cohort_payback_curves")

    scen = reallocation(unit, sql["monthly_cac_trend"])
    save(scen, "clvcac_budget_reallocation")
    print(scen[["channel", "budget", "new_budget", "customers", "new_customers", "delta_value"]].to_string(index=False))
    tot_before, tot_after = scen.value_before.sum(), scen.value_after.sum()
    print(f"Total CLV created: before {tot_before/1e7:.1f} Cr -> after {tot_after/1e7:.1f} Cr "
          f"(+{(tot_after/tot_before-1):.1%}) at same total budget")

    # ---- charts
    fig, ax = plt.subplots()
    u = unit.sort_values("ltv_cac_ratio")
    colors = [PALETTE["red"] if r < 3 else PALETTE["teal"] for r in u.ltv_cac_ratio]
    ax.barh(u.channel, u.ltv_cac_ratio, color=colors)
    ax.axvline(3, ls="--", color=PALETTE["grey"]); ax.text(3.2, 0.1, "3x benchmark", color=PALETTE["grey"])
    ax.set_title("LTV : CAC by channel (red = below 3x)"); ax.set_xlabel("LTV / CAC")
    savefig(fig, "02_ltv_cac_by_channel")

    fig, ax = plt.subplots()
    s = sql["spend_share_vs_revenue_share"].set_index("channel")
    s.plot.bar(ax=ax, color=[PALETTE["navy"], PALETTE["amber"]]); ax.set_ylabel("% of total")
    ax.set_title("Where the money goes vs where revenue comes from"); ax.tick_params(axis="x", rotation=25)
    savefig(fig, "02_spend_vs_revenue_share")

    fig, ax = plt.subplots()
    cac = unit.set_index("channel").cac
    for ch in ["LinkedIn Ads", "Outbound Sales", "Paid Search", "Referral", "Organic Search"]:
        c = curves[curves.channel == ch]
        ax.plot(c.months_since_signup, c.cum_gross_margin_per_customer / cac[ch], label=ch, lw=2)
    ax.axhline(1, color="black", lw=1); ax.set_ylim(0, 8); ax.legend(fontsize=8)
    ax.set_title("Payback curve: cumulative gross margin / CAC (crosses 1 = paid back)")
    ax.set_xlabel("Months since signup")
    savefig(fig, "02_payback_curves")
    print("done")


if __name__ == "__main__":
    main()
