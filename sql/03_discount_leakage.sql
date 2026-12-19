-- =====================================================================
-- PROJECT 3: PRICING & DISCOUNT LEAKAGE
-- Business question: did discounts buy us volume / retention, or just give margin away?
-- Policy: up to 15% discount is "normal"; anything above is leakage candidate.
-- =====================================================================

-- name: discount_band_summary
SELECT discount_band,
       COUNT(*)                                               AS deals,
       ROUND(AVG(seats), 1)                                   AS avg_seats,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1)           AS churn_pct,
       ROUND(AVG(n_addons), 2)                                AS avg_addons,
       SUM(discount_mrr) * 12                                 AS annual_discount_given_inr
FROM v_customer
GROUP BY discount_band ORDER BY MIN(discount_pct);

-- name: band_by_segment
-- Compare like-with-like: naive averages are fooled because big customers get bigger discounts
SELECT company_size, discount_band,
       COUNT(*)                                     AS deals,
       ROUND(AVG(seats), 1)                         AS avg_seats,
       ROUND(100.0 * SUM(is_churned) / COUNT(*), 1) AS churn_pct
FROM v_customer GROUP BY company_size, discount_band
ORDER BY company_size, MIN(discount_pct);

-- name: leakage_by_channel
SELECT acquisition_channel                                          AS channel,
       COUNT(*)                                                     AS active_accounts,
       ROUND(AVG(discount_pct), 1)                                  AS avg_discount_pct,
       SUM(CASE WHEN discount_pct > 15 THEN 1 ELSE 0 END)           AS accounts_above_policy,
       ROUND(SUM(CASE WHEN discount_pct > 15
                      THEN (discount_pct - 15) / 100.0 * list_mrr ELSE 0 END) * 12, 0) AS annual_leakage_inr,
       ROUND(100.0 * SUM(subscription_mrr) / SUM(list_mrr), 1)      AS price_realisation_pct
FROM v_customer WHERE is_churned = 0
GROUP BY acquisition_channel ORDER BY annual_leakage_inr DESC;

-- name: leakage_by_approver
SELECT discount_approved_by                                          AS approver,
       COUNT(*)                                                      AS active_accounts,
       ROUND(AVG(discount_pct), 1)                                   AS avg_discount_pct,
       ROUND(SUM(CASE WHEN discount_pct > 15
                      THEN (discount_pct - 15) / 100.0 * list_mrr ELSE 0 END) * 12, 0) AS annual_leakage_inr
FROM v_customer WHERE is_churned = 0
GROUP BY discount_approved_by ORDER BY annual_leakage_inr DESC;

-- name: top_leakage_accounts
SELECT customer_id, company_size, acquisition_channel, discount_pct, discount_approved_by,
       list_mrr, subscription_mrr,
       ROUND((discount_pct - 15) / 100.0 * list_mrr * 12, 0) AS annual_leakage_inr
FROM v_customer
WHERE is_churned = 0 AND discount_pct > 15
ORDER BY annual_leakage_inr DESC LIMIT 100;

-- name: outbound_rep_pattern
-- Outbound deals with unusually deep discounts (>= 30%)
SELECT company_size,
       COUNT(*) AS outbound_deals,
       SUM(CASE WHEN discount_pct >= 30 THEN 1 ELSE 0 END) AS deep_discount_deals,
       ROUND(100.0 * SUM(CASE WHEN discount_pct >= 30 THEN 1 ELSE 0 END) / COUNT(*), 1) AS deep_discount_pct
FROM v_customer WHERE acquisition_channel = 'Outbound Sales' GROUP BY company_size;
