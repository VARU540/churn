-- =====================================================================
-- CloudNest analytics schema (SQLite; ANSI-friendly, notes for PostgreSQL)
-- Tables loaded from data/raw: customers, addons, monthly_revenue,
--                              marketing_spend, product_catalog
-- =====================================================================
CREATE INDEX IF NOT EXISTS ix_cust_id      ON customers(customer_id);
CREATE INDEX IF NOT EXISTS ix_cust_channel ON customers(acquisition_channel);
CREATE INDEX IF NOT EXISTS ix_addon_cust   ON addons(customer_id);
CREATE INDEX IF NOT EXISTS ix_rev_cust     ON monthly_revenue(customer_id);

-- One row per customer with business-ready flags (single source of truth for all 4 projects)
DROP VIEW IF EXISTS v_customer;
CREATE VIEW v_customer AS
SELECT
    c.*,
    CASE WHEN c.status = 'Churned' THEN 1 ELSE 0 END                         AS is_churned,
    COALESCE(a.n_addons, 0)                                                  AS n_addons,
    COALESCE(a.addon_mrr, 0)                                                 AS addon_mrr,
    c.subscription_mrr + COALESCE(a.addon_mrr, 0)                            AS current_mrr,
    c.list_mrr - c.subscription_mrr                                          AS discount_mrr,
    strftime('%Y-%m-01', c.signup_date)                                      AS cohort_month,
    CASE WHEN c.discount_pct <= 5  THEN '0-5%'
         WHEN c.discount_pct <= 10 THEN '6-10%'
         WHEN c.discount_pct <= 15 THEN '11-15%'
         WHEN c.discount_pct <= 20 THEN '16-20%'
         WHEN c.discount_pct <= 25 THEN '21-25%'
         WHEN c.discount_pct <= 30 THEN '26-30%'
         ELSE '31%+' END                                                     AS discount_band
FROM customers c
LEFT JOIN (SELECT customer_id, COUNT(*) AS n_addons, SUM(monthly_price) AS addon_mrr
           FROM addons GROUP BY customer_id) a USING (customer_id);

-- Per-customer lifetime revenue to date
DROP VIEW IF EXISTS v_customer_revenue;
CREATE VIEW v_customer_revenue AS
SELECT customer_id,
       COUNT(*)                AS billed_months,
       SUM(total_mrr)          AS lifetime_revenue,
       AVG(total_mrr)          AS avg_mrr
FROM monthly_revenue GROUP BY customer_id;
