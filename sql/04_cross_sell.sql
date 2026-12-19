-- =====================================================================
-- PROJECT 4: CROSS-SELL / UPSELL
-- Business question: which active accounts should sales pitch which add-on next?
-- =====================================================================

-- name: attach_rate_by_product
SELECT product, COUNT(DISTINCT customer_id) AS customers_with_addon,
       ROUND(100.0 * COUNT(DISTINCT customer_id) / (SELECT COUNT(*) FROM customers), 1) AS attach_rate_pct,
       MAX(monthly_price) AS monthly_price
FROM addons GROUP BY product ORDER BY attach_rate_pct DESC;

-- name: attach_rate_by_plan
SELECT c.plan, a.product,
       ROUND(100.0 * COUNT(DISTINCT a.customer_id) /
             (SELECT COUNT(*) FROM customers c2 WHERE c2.plan = c.plan), 1) AS attach_rate_pct
FROM customers c JOIN addons a USING (customer_id)
GROUP BY c.plan, a.product ORDER BY c.plan, attach_rate_pct DESC;

-- name: attach_rate_by_industry
SELECT c.industry, a.product,
       ROUND(100.0 * COUNT(DISTINCT a.customer_id) /
             (SELECT COUNT(*) FROM customers c2 WHERE c2.industry = c.industry), 1) AS attach_rate_pct
FROM customers c JOIN addons a USING (customer_id)
GROUP BY c.industry, a.product ORDER BY c.industry, attach_rate_pct DESC;

-- name: basket_pairs
-- Market-basket analysis: support, confidence, lift for every add-on pair
WITH n AS (SELECT COUNT(*) AS total FROM customers),
single AS (SELECT product, COUNT(DISTINCT customer_id) AS cnt FROM addons GROUP BY product),
pairs AS (
    SELECT a.product AS item_a, b.product AS item_b, COUNT(*) AS both_cnt
    FROM addons a JOIN addons b ON a.customer_id = b.customer_id AND a.product <> b.product
    GROUP BY a.product, b.product
)
SELECT p.item_a AS if_has, p.item_b AS then_likely_buys,
       p.both_cnt AS customers_with_both,
       ROUND(100.0 * p.both_cnt / n.total, 2)                         AS support_pct,
       ROUND(100.0 * p.both_cnt / sa.cnt, 1)                          AS confidence_pct,
       ROUND((1.0 * p.both_cnt / sa.cnt) / (1.0 * sb.cnt / n.total), 2) AS lift
FROM pairs p JOIN single sa ON sa.product = p.item_a JOIN single sb ON sb.product = p.item_b, n
ORDER BY lift DESC;

-- name: addon_stickiness
-- Do customers with more add-ons churn less?
SELECT n_addons, COUNT(*) AS customers,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct,
       ROUND(AVG(current_mrr), 0) AS avg_mrr
FROM v_customer GROUP BY n_addons ORDER BY n_addons;

-- name: usage_signal_whitespace
-- Rule-based whitespace: active accounts using the need but not paying for the add-on
SELECT 'API Access' AS product, COUNT(*) AS accounts, COUNT(*) * 799 * 12 AS annual_potential_inr
FROM v_customer WHERE is_churned = 0 AND api_calls_30d >= 100
  AND customer_id NOT IN (SELECT customer_id FROM addons WHERE product = 'API Access')
UNION ALL
SELECT 'Advanced Analytics', COUNT(*), COUNT(*) * 1499 * 12
FROM v_customer WHERE is_churned = 0 AND report_exports_30d >= 10
  AND customer_id NOT IN (SELECT customer_id FROM addons WHERE product = 'Advanced Analytics')
UNION ALL
SELECT 'Workflow Automation', COUNT(*), COUNT(*) * 1999 * 12
FROM v_customer WHERE is_churned = 0 AND manual_workflow_runs_30d >= 15
  AND customer_id NOT IN (SELECT customer_id FROM addons WHERE product = 'Workflow Automation')
UNION ALL
SELECT 'Security Suite', COUNT(*), COUNT(*) * 999 * 12
FROM v_customer WHERE is_churned = 0 AND compliance_requests_90d >= 2
  AND customer_id NOT IN (SELECT customer_id FROM addons WHERE product = 'Security Suite')
UNION ALL
SELECT 'Priority Support', COUNT(*), COUNT(*) * 2499 * 12
FROM v_customer WHERE is_churned = 0 AND support_tickets_90d >= 5
  AND customer_id NOT IN (SELECT customer_id FROM addons WHERE product = 'Priority Support');
