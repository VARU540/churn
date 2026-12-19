-- =====================================================================
-- PROJECT 1: CUSTOMER CHURN  (run via src/common.run_sql_file)
-- Business question: who is leaving, how fast, why, and how much ARR is at stake?
-- =====================================================================

-- name: churn_by_contract
SELECT contract_type,
       COUNT(*)                                     AS customers,
       SUM(is_churned)                              AS churned,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct,
       ROUND(1.0 * SUM(is_churned) / SUM(tenure_months) * 100, 2) AS monthly_churn_pct
FROM v_customer GROUP BY contract_type ORDER BY churn_pct DESC;

-- name: churn_by_segment
SELECT company_size, plan,
       COUNT(*) AS customers,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct,
       ROUND(AVG(current_mrr), 0) AS avg_mrr
FROM v_customer GROUP BY company_size, plan ORDER BY company_size, plan;

-- name: churn_by_channel
SELECT acquisition_channel,
       COUNT(*) AS customers,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct
FROM v_customer GROUP BY acquisition_channel ORDER BY churn_pct DESC;

-- name: churn_by_engagement_band   (usage is the strongest early signal)
SELECT CASE WHEN feature_adoption_score < 40 THEN '1. Low (<40)'
            WHEN feature_adoption_score < 60 THEN '2. Medium (40-59)'
            WHEN feature_adoption_score < 80 THEN '3. High (60-79)'
            ELSE '4. Power (80+)' END AS adoption_band,
       COUNT(*) AS customers,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct
FROM v_customer GROUP BY adoption_band ORDER BY adoption_band;

-- name: churn_by_support_and_payment
SELECT CASE WHEN support_tickets_90d >= 6 THEN '6+ tickets'
            WHEN support_tickets_90d >= 3 THEN '3-5 tickets'
            ELSE '0-2 tickets' END AS ticket_band,
       CASE WHEN late_payments_12m >= 1 THEN 'Late payer' ELSE 'On time' END AS payment_behaviour,
       COUNT(*) AS customers,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct
FROM v_customer GROUP BY ticket_band, payment_behaviour ORDER BY ticket_band, payment_behaviour;

-- name: monthly_revenue_churn
-- Logo + revenue churn per month (revenue lost = last MRR of customers who left that month)
WITH last_mrr AS (
    SELECT customer_id, total_mrr AS last_mrr FROM monthly_revenue m
    WHERE month = (SELECT MAX(month) FROM monthly_revenue m2 WHERE m2.customer_id = m.customer_id)
)
SELECT strftime('%Y-%m', c.churn_date) AS churn_month,
       COUNT(*)                         AS customers_lost,
       SUM(l.last_mrr)                  AS mrr_lost
FROM v_customer c JOIN last_mrr l USING (customer_id)
WHERE c.is_churned = 1
GROUP BY churn_month ORDER BY churn_month;

-- name: cohort_retention
-- Share of each signup-quarter cohort still active after N months (only customers old enough for horizon N)
WITH cohort AS (
    SELECT customer_id,
           strftime('%Y', signup_date) || '-Q' || ((CAST(strftime('%m', signup_date) AS INT) + 2) / 3) AS cohort_q,
           tenure_months, is_churned,
           (2026 - CAST(strftime('%Y', signup_date) AS INT)) * 12 + (11 - CAST(strftime('%m', signup_date) AS INT)) AS age_months
    FROM v_customer
), horizons(m) AS (VALUES (3),(6),(12),(18),(24))
SELECT cohort_q, m AS months_since_signup,
       COUNT(*) AS cohort_size,
       ROUND(100.0 * SUM(CASE WHEN is_churned = 0 OR tenure_months > m THEN 1 ELSE 0 END) / COUNT(*), 1) AS retained_pct
FROM cohort JOIN horizons ON cohort.age_months >= horizons.m
GROUP BY cohort_q, m
ORDER BY cohort_q, m;

-- name: at_risk_rule_based
-- Simple rules-of-thumb list (baseline we try to beat with the ML model)
SELECT customer_id, company_size, plan, contract_type, current_mrr,
       feature_adoption_score, support_tickets_90d, late_payments_12m, days_since_last_login
FROM v_customer
WHERE is_churned = 0
  AND ( (feature_adoption_score < 40 AND days_since_last_login > 14)
     OR (support_tickets_90d >= 6 AND late_payments_12m >= 1) )
ORDER BY current_mrr DESC
LIMIT 200;

-- name: arr_at_risk_summary
SELECT COUNT(*) AS rule_flagged_accounts, SUM(current_mrr) * 12 AS arr_at_risk_inr
FROM v_customer
WHERE is_churned = 0
  AND ( (feature_adoption_score < 40 AND days_since_last_login > 14)
     OR (support_tickets_90d >= 6 AND late_payments_12m >= 1) );
