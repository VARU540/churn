# Power BI dashboard - build guide (≈45 min)

> A `.pbix` file can only be authored in **Power BI Desktop (Windows)**, so this folder gives you everything needed
> to assemble it quickly: clean tables (`data/`), all DAX (`measures.dax`), a theme (`theme.json`) and a page-by-page layout.

## 1. Load data
1. Power BI Desktop → **Get Data → Text/CSV** (or *Folder*) → load every CSV in `powerbi/data/`.
   (Optional: use `load_all_tables.pq` with a `DataFolder` parameter so the path is portable.)
2. Check types: dates (`signup_date`, `month`, `start_date`) = Date; money columns = Whole/Decimal number.
3. **View → Themes → Browse for themes →** `theme.json`.

## 2. Data model (Model view)
| From (1) | To (many) | Notes |
|---|---|---|
| `dim_customer[customer_id]` | `fact_revenue[customer_id]`, `fact_addon[customer_id]`, `nbo[customer_id]` | single direction |
| `dim_channel[channel]` | `fact_marketing[channel]` and `dim_customer[acquisition_channel]` | `dim_channel` = calculated table (see `measures.dax`) |
| `dim_date[Date]` | `fact_revenue[month]`, `fact_marketing[month]` | calculated table, mark as Date table |
| `dim_product[product]` | `fact_addon[product]` | |

Standalone tables (no relationships needed): `channel_unit_economics`, `budget_reallocation`, `leakage_by_channel`,
`leakage_by_approver`, `discount_waterfall`, `discount_effects`, `repricing_scenarios`, `basket_pairs`, `whitespace`,
`churn_cohort_retention`, `churn_feature_importance`, `churn_model_metrics`, `crosssell_model_metrics`.

## 3. Measures
Create an empty table `_Measures` (Home → Enter data) and paste everything from `measures.dax`.
Create two **What-if parameters** (Modeling → New parameter): *Save rate* (0-60%, default 25%) and *Policy cap %* (10-30, default 15) and wire them into `Expected ARR Saved` and `Leakage ARR`.

## 4. Pages
**Page 1 - Executive overview**  
KPI cards: `ARR (Cr)`, `Active Customers`, `Logo Churn %`, `ARR at Risk (Model)`, `Leakage ARR`, `NBO Expected Value`.  
Line: MRR by month (`fact_revenue`). Bar: ARR by `company_size`. Slicers: Year, Channel, Segment.

**Page 2 - Churn & retention (Project 1)**  
- Matrix: `churn_cohort_retention` (rows cohort_q, cols months_since_signup, values retained_pct) with conditional-format colour scale.  
- Column: churn % by contract type; by adoption band.  
- Bar: `churn_feature_importance`.  
- **Table: early-warning list** (`churn_scores`: customer, MRR, probability, tier, top drivers, recommended action) filtered to `risk_tier = High`, sorted by `arr_at_risk_inr`. Add a drill-through page per customer.

**Page 3 - Channel economics (Project 2)**  
- Table/heat: `channel_unit_economics` (CAC, ARPA, CLV, LTV:CAC, payback) with LTV:CAC status icon (red <3).  
- Clustered bar: `Spend Share %` vs `Revenue Share %` by channel.  
- Line: `channel_payback_curves` (x months_since_signup, y cum_gross_margin_per_customer, legend channel).  
- Scenario: `budget_reallocation` (budget vs new_budget, delta_value).

**Page 4 - Pricing & discount leakage (Project 3)**  
- Waterfall: `discount_waterfall` (List ARR → within policy → leakage → net).  
- Bar: `leakage_by_channel`; Column: `leakage_by_approver`.  
- Table: `top_leakage_accounts` (top 25).  
- Text card with the regression result from `discount_effects` ("above 15%: no significant effect").

**Page 5 - Cross-sell (Project 4)**  
- Column: attach rate by product; Matrix: `basket_pairs` (if_has × then_likely_buys, values lift) heat-mapped.  
- Column: `addon_stickiness` (churn % by number of add-ons).  
- Table: `nbo` filtered to `play = "Sales-ready: pitch now"` (customer, product, propensity, expected value).  

## 5. Publish ("deploy")
1. **Home → Publish → My workspace** (free Microsoft work/school account required; personal Gmail accounts are not accepted by Power BI Service).  
2. In the Service open the report → **File → Embed report → Publish to web (public)** to get a public link for your resume/portfolio *(use only because the data is synthetic)*.  
3. Save `CloudNest_Revenue_Growth.pbix` into this folder, add 4 screenshots to `reports/figures/`, and link the public report from the main `README.md`.
