"""Builds the 4 project notebooks (and executes them so charts/outputs are saved inside the .ipynb)."""
from pathlib import Path
import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks"
NB.mkdir(exist_ok=True)

SETUP = '''import sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "{proj}")]
import numpy as np, pandas as pd, matplotlib.pyplot as plt
from IPython.display import display, Image
from common import *
from viz import style, PALETTE
style(); pd.options.display.float_format = "{{:,.2f}}".format
con = get_conn()
'''


def nb(cells, name):
    n = nbf.v4.new_notebook()
    n.cells = [nbf.v4.new_markdown_cell(c) if k == "md" else nbf.v4.new_code_cell(c) for k, c in cells]
    n.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(n, {"metadata": {"path": str(NB)}})
    nbf.write(n, NB / name)
    print("wrote", name)


# ------------------------------------------------------------------ 1. churn
nb([
 ("md", """# Project 1 - Customer Churn: who leaves, why, and how much ARR is at risk
**Company:** CloudNest (synthetic B2B SaaS, ~6,000 customers, 2023-2026)  
**Business question:** Which accounts will we lose, what is driving it, and which ones should Customer Success call *this week*?  
**Deliverables:** churn model + early-warning list with reasons and recommended action + ARR-at-risk number for leadership."""),
 ("code", SETUP.format(proj="01_churn_prediction") + "import churn_pipeline as cp\ndf = cp.load()\nprint(df.shape, 'overall churn:', round(df.is_churned.mean()*100,1), '%')\ndf.head(3)"),
 ("md", "## 1. Exploratory analysis in SQL\nAll business cuts live in `sql/01_churn.sql`."),
 ("code", "sql = run_sql_file(SQL_DIR/'01_churn.sql', con)\ndisplay(sql['churn_by_contract']); display(sql['churn_by_channel']); display(sql['churn_by_engagement_band'])"),
 ("code", """fig, axes = plt.subplots(1, 3, figsize=(15, 4))
t = sql['churn_by_contract']; axes[0].bar(t.contract_type, t.churn_pct, color=PALETTE['amber']); axes[0].set_title('Churn % by contract')
t = sql['churn_by_channel']; axes[1].barh(t.acquisition_channel[::-1], t.churn_pct[::-1], color=PALETTE['navy']); axes[1].set_title('Churn % by channel')
t = sql['churn_by_engagement_band']; axes[2].bar(t.adoption_band.str[3:], t.churn_pct, color=PALETTE['red']); axes[2].set_title('Churn % by adoption'); axes[2].tick_params(axis='x', rotation=15)
plt.tight_layout(); plt.show()"""),
 ("md", "## 2. Survival view (Kaplan-Meier)\nSome customers are still active (censored), so plain churn % is biased by customer age. Kaplan-Meier handles that correctly."),
 ("code", """def kaplan_meier(durations, events):
    d = pd.DataFrame({'t': durations, 'e': events}).sort_values('t')
    at_risk, s, out = len(d), 1.0, [(0, 1.0)]
    for t, g in d.groupby('t'):
        deaths = g.e.sum()
        s *= 1 - deaths / at_risk
        out.append((t, s)); at_risk -= len(g)
    return pd.DataFrame(out, columns=['month', 'survival'])

fig, ax = plt.subplots()
for c, col in zip(['Monthly', 'Annual', 'Two-Year'], [PALETTE['red'], PALETTE['amber'], PALETTE['teal']]):
    s = df[df.contract_type == c]; km = kaplan_meier(s.tenure_months, s.is_churned)
    ax.step(km.month, km.survival, where='post', label=c, color=col, lw=2)
ax.set_title('Probability a customer is still with us after N months'); ax.set_xlabel('Months'); ax.set_ylim(0, 1.02); ax.legend(); plt.show()"""),
 ("md", "## 3. Modelling\nWe compare an interpretable logistic regression, gradient boosting and the simple rule-of-thumb list from SQL. `main()` trains, evaluates on a hold-out set, builds out-of-fold scores for every customer, and writes the early-warning list."),
 ("code", "cp.main()\nmetrics = pd.read_csv(PROCESSED/'churn_model_metrics.csv'); display(metrics)"),
 ("code", """from sklearn.model_selection import train_test_split
X, y = df[cp.NUMERIC + cp.CATEGORICAL], df.is_churned.values
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.25, stratify=y, random_state=7)
m = cp.Pipeline([('prep', cp.build_preprocessor()), ('clf', cp.LogisticRegression(max_iter=2000, C=.5))]).fit(Xtr, ytr)
p = m.predict_proba(Xte)[:, 1]
cal = pd.DataFrame({'p': p, 'y': yte}); cal['decile'] = pd.qcut(cal.p, 10, labels=False, duplicates='drop') + 1
cal = cal.groupby('decile').agg(predicted=('p', 'mean'), actual=('y', 'mean')).round(3)
display(cal)
cal.plot(marker='o', color=[PALETTE['navy'], PALETTE['red']]); plt.title('Calibration by risk decile'); plt.ylabel('churn rate'); plt.show()"""),
 ("code", "imp = pd.read_csv(PROCESSED/'churn_feature_importance.csv'); display(imp.head(10))\nImage(str(FIGS/'01_churn_feature_importance.png'))"),
 ("md", "## 4. The early-warning list (what Customer Success actually receives)"),
 ("code", "scores = pd.read_csv(PROCESSED/'churn_scores.csv')\ndisplay(scores.head(15)[['customer_id','company_size','plan','current_mrr','churn_probability','risk_tier','arr_at_risk_inr','top_risk_drivers','recommended_action']])"),
 ("code", "import json; impact = json.loads((PROCESSED/'churn_business_impact.json').read_text()); print(json.dumps(impact, indent=2))"),
 ("md", """## 5. Findings & recommendations
* **Contract type is the biggest structural lever:** monthly contracts churn ~6x more than two-year. Move at-risk monthly accounts to annual with a small incentive.
* **Usage predicts churn before billing does:** accounts with feature adoption <40 churn ~4.5x more than 80+. Trigger CSM onboarding when adoption stays <40 for 30 days.
* **Channel quality matters:** LinkedIn-sourced customers churn most (see Project 2 for the money side).
* **Model beats rules:** ROC-AUC ~0.78 vs ~0.53 for the rule list; the top 10% of scored accounts contain ~2.5x the churners of a random 10%.
* **Playbook economics (assumption: 25% save rate, Rs 5k per contact):** working the top-200 list returns several times its cost.

**Limitations (be honest in interviews):** synthetic data; features are a snapshot, not a time series, so this is churn *propensity*, not a dated 90-day forecast. With real data, rebuild features at fixed cut-off dates and predict churn in the next 90 days."""),
], "01_churn_prediction.ipynb")

# ------------------------------------------------------------------ 2. CLV vs CAC
nb([
 ("md", """# Project 2 - CLV vs CAC: which acquisition channels create value?
**Business question:** Marketing spent ~Rs 54 Cr across 7 channels. Which channels pay back, which burn cash, and how should the budget move?"""),
 ("code", SETUP.format(proj="02_clv_vs_cac") + "import clv_cac_pipeline as cc\ncc.main()\nunit = pd.read_csv(PROCESSED/'clvcac_channel_unit_economics.csv'); unit"),
 ("md", "**How the numbers are built** (SQL in `sql/02_clv_cac.sql`): CAC = channel spend / new customers; ARPA = average billed MRR (subscription + add-ons); monthly churn = churn events / customer-months; lifetime = 1/churn capped at 60 months; CLV = ARPA x 78% gross margin x lifetime."),
 ("code", "Image(str(FIGS/'02_ltv_cac_by_channel.png'))"),
 ("code", "Image(str(FIGS/'02_spend_vs_revenue_share.png'))"),
 ("md", "## The same channel can be good for one segment and terrible for another"),
 ("code", "seg = pd.read_csv(PROCESSED/'clvcac_segment_channel_economics.csv'); seg[seg.channel.isin(['LinkedIn Ads','Outbound Sales'])]"),
 ("md", "## Payback curves from real cohort revenue"),
 ("code", "Image(str(FIGS/'02_payback_curves.png'))"),
 ("md", "## Budget reallocation scenario (same total budget)\nAssumptions: diminishing returns (elasticity 0.6), a destination channel can absorb at most +60% budget, 50% of LinkedIn Ads budget moved."),
 ("code", "scen = pd.read_csv(PROCESSED/'clvcac_budget_reallocation.csv'); display(scen[['channel','budget','new_budget','customers','new_customers','delta_value']])\nprint('CLV created: before %.1f Cr -> after %.1f Cr' % (scen.value_before.sum()/1e7, scen.value_after.sum()/1e7))"),
 ("md", """## Findings & recommendations
* **LinkedIn Ads uses ~21% of spend but returns ~4% of revenue** and has LTV:CAC ~1.6x (28-month payback). It attracts small SMB accounts with the highest churn.
* **Referral, Organic and Partner are the efficient engines** (LTV:CAC 20-40x, payback <= 3 months) but receive only ~13% of the budget. They cannot absorb unlimited money, so scale gradually and invest in referral programme mechanics.
* **Outbound Sales is the biggest spender (42%)**: healthy on paper (7x) but slow payback (~8 months) and heavy discounting (see Project 3).
* **Moving half of LinkedIn's budget** into the efficient channels creates ~10% more lifetime value at the same total spend (scenario above).

**Caveat:** CLV uses a 5-year cap and constant margin; with real data use cohort-based CLV and contribution margin by plan."""),
], "02_clv_vs_cac.ipynb")

# ------------------------------------------------------------------ 3. discount leakage
nb([
 ("md", """# Project 3 - Pricing & Discount Leakage
**Business question:** Sales gives discounts to win deals. Did they buy us volume and retention, or did we just give margin away? Where is the leakage and who approved it?"""),
 ("code", SETUP.format(proj="03_discount_leakage") + "import discount_pipeline as dp\ndp.main()\nwf = pd.read_csv(PROCESSED/'discount_waterfall.csv'); wf"),
 ("code", "Image(str(FIGS/'03_discount_waterfall.png'))"),
 ("md", "## Naive view vs like-for-like view\nBig customers get bigger discounts, so comparing bands naively makes discounts look magical. Compare within segment instead."),
 ("code", "sql = run_sql_file(SQL_DIR/'03_discount_leakage.sql', con)\ndisplay(sql['discount_band_summary']); display(sql['band_by_segment'].query(\"company_size=='SMB'\"))"),
 ("md", "## Statistical test: piecewise regression\nSlope **inside** policy (0-15%) vs slope **above** policy, controlling for segment, plan, channel, contract type, adoption and tickets."),
 ("code", "eff = pd.read_csv(PROCESSED/'discount_effects.csv'); eff"),
 ("code", "display(sql['leakage_by_channel']); display(sql['leakage_by_approver']); display(sql['outbound_rep_pattern'])\nImage(str(FIGS/'03_discount_effects_and_leakage.png'))"),
 ("md", "## What if we cap discounts? (existing accounts at renewal)"),
 ("code", "pd.read_csv(PROCESSED/'discount_repricing_scenarios.csv')"),
 ("md", """## Findings & recommendations
* **~Rs 16.5 Cr of annual revenue (11.6% of list ARR) is discount above the 15% policy line**; 2/3 of it sits in Outbound Sales, and ~64% sits with VP-level approvals.
* **Discounts up to 15% work:** each point improves deal size ~1.3% and reduces churn odds ~2.8% (both significant). **Above 15%: no measurable effect** on either (p = 0.70 and 0.78).
* **Rep behaviour, not customer need:** 84% of Outbound Enterprise deals carry 30%+ discounts.
* **Do not blindly re-price existing accounts:** break-even is only ~10-14% of affected accounts walking, so re-pricing existing customers is risky. Fix the *flow*: a deal desk, discount guardrails in CPQ above 20%, and approval analytics for new deals and renewals.

**Caveat:** the regression shows association controlled for observed factors; an A/B test on discount guardrails is the stronger proof."""),
], "03_discount_leakage.ipynb")

# ------------------------------------------------------------------ 4. cross-sell
nb([
 ("md", """# Project 4 - Cross-sell / Upsell: which account should sales pitch which add-on?
**Business question:** Five add-ons exist (Analytics, Security, Automation, API, Priority Support). Which active accounts are most likely to buy which one next, and what is it worth?"""),
 ("code", SETUP.format(proj="04_cross_sell") + "import cross_sell_pipeline as cs\ncs.main()\nsql = run_sql_file(SQL_DIR/'04_cross_sell.sql', con)\ndisplay(sql['attach_rate_by_product']); display(sql['addon_stickiness'])"),
 ("md", "## Market-basket analysis (support / confidence / lift)"),
 ("code", "sql['basket_pairs'].head(8)"),
 ("code", "Image(str(FIGS/'04_addons_vs_churn.png'))"),
 ("md", "## Propensity models (one per add-on, 5-fold out-of-fold scoring)"),
 ("code", "pd.read_csv(PROCESSED/'crosssell_model_metrics.csv')"),
 ("md", "## Next-best-offer list"),
 ("code", "nbo = pd.read_csv(PROCESSED/'crosssell_next_best_offer.csv')\ndisplay(nbo.head(15)[['customer_id','company_size','plan','product','propensity','expected_annual_value_inr','risk_tier','play']])\nnbo.groupby('play').agg(accounts=('customer_id','count'), expected_value=('expected_annual_value_inr','sum'))"),
 ("code", "display(sql['usage_signal_whitespace']); Image(str(FIGS/'04_nbo_value_by_product.png'))"),
 ("md", """## Findings & recommendations
* **Add-ons are retention, not just revenue:** customers with 0 add-ons churn ~34% vs ~11% with 4. Cross-sell doubles as churn prevention.
* **Natural bundles:** Analytics + Automation (lift 1.34) and Security + Priority Support (lift 1.23) -> sell as packages.
* **Industry fit:** BFSI over-indexes on Security (39% attach); IT/SaaS on API.
* **Usage signals reveal whitespace:** accounts already doing the behaviour the add-on automates (heavy API calls, many report exports, many manual workflow runs) but not paying for it.
* **Play design:** high-propensity + low churn risk -> sales pitch now; high churn risk -> retention call first (the model joins Project 1 scores)."""),
], "04_cross_sell.ipynb")
