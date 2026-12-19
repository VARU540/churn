-- =====================================================================
-- PROJECT 2: CLV vs CAC BY ACQUISITION CHANNEL
-- Business question: which channels create profitable customers, which burn cash?
-- Assumptions: gross margin 78%, customer lifetime capped at 60 months.
-- =====================================================================

-- name: channel_unit_economics
WITH params AS (SELECT 0.78 AS gm, 60.0 AS cap_months),
spend AS (
    SELECT channel, SUM(spend_inr) AS spend_inr, SUM(new_customers) AS new_customers, SUM(leads) AS leads
    FROM marketing_spend GROUP BY channel
),
cust AS (
    SELECT c.acquisition_channel AS channel,
           COUNT(*)                          AS customers,
           SUM(c.is_churned)                 AS churned,
           SUM(c.tenure_months)              AS customer_months,
           AVG(r.avg_mrr)                    AS arpa
    FROM v_customer c JOIN v_customer_revenue r USING (customer_id)
    GROUP BY c.acquisition_channel
)
SELECT s.channel,
       s.new_customers,
       s.spend_inr,
       ROUND(1.0 * s.spend_inr / s.new_customers, 0)                              AS cac,
       ROUND(100.0 * s.new_customers / s.leads, 1)                                AS lead_to_customer_pct,
       ROUND(cu.arpa, 0)                                                          AS arpa,
       ROUND(100.0 * cu.churned / cu.customer_months, 2)                          AS monthly_churn_pct,
       ROUND(MIN(1.0 * cu.customer_months / MAX(cu.churned, 1), p.cap_months), 1) AS expected_lifetime_months,
       ROUND(cu.arpa * p.gm * MIN(1.0 * cu.customer_months / MAX(cu.churned, 1), p.cap_months), 0) AS clv,
       ROUND(cu.arpa * p.gm * MIN(1.0 * cu.customer_months / MAX(cu.churned, 1), p.cap_months)
             / (1.0 * s.spend_inr / s.new_customers), 2)                          AS ltv_cac_ratio,
       ROUND((1.0 * s.spend_inr / s.new_customers) / (cu.arpa * p.gm), 1)         AS payback_months
FROM spend s JOIN cust cu ON cu.channel = s.channel CROSS JOIN params p
ORDER BY ltv_cac_ratio DESC;

-- name: segment_channel_economics
-- Same channel can be great for Enterprise and terrible for SMB -> look one level deeper
SELECT acquisition_channel AS channel, company_size,
       COUNT(*)                                          AS customers,
       ROUND(AVG(r.avg_mrr), 0)                          AS arpa,
       ROUND(100.0 * SUM(is_churned) / SUM(tenure_months), 2) AS monthly_churn_pct
FROM v_customer c JOIN v_customer_revenue r USING (customer_id)
GROUP BY acquisition_channel, company_size
ORDER BY channel, company_size;

-- name: monthly_cac_trend
SELECT month, channel, spend_inr, new_customers,
       ROUND(1.0 * spend_inr / new_customers, 0) AS cac
FROM marketing_spend ORDER BY month, channel;

-- name: spend_share_vs_revenue_share
WITH rev AS (
    SELECT c.acquisition_channel AS channel, SUM(m.total_mrr) AS revenue
    FROM monthly_revenue m JOIN customers c USING (customer_id) GROUP BY 1
), sp AS (SELECT channel, SUM(spend_inr) AS spend FROM marketing_spend GROUP BY 1)
SELECT sp.channel,
       ROUND(100.0 * sp.spend   / (SELECT SUM(spend)   FROM sp), 1) AS spend_share_pct,
       ROUND(100.0 * rev.revenue / (SELECT SUM(revenue) FROM rev), 1) AS revenue_share_pct
FROM sp JOIN rev USING (channel) ORDER BY spend_share_pct DESC;
