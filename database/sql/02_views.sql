-- =============================================================================
-- 02_views.sql
-- Reusable analytical views sitting on top of the fact/dimension tables.
-- SQL reporting views for independent PostgreSQL analysis.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- vw_order_details: fully denormalized order grain, one row per line item
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_order_details AS
SELECT
    o.order_id, o.line_seq, o.order_date, o.order_year, o.order_month,
    o.order_quarter, o.year_month, o.order_day_of_week, o.is_weekend, o.is_holiday_season,
    c.customer_id, c.customer_name, c.customer_type, c.region, c.country AS customer_country, c.city,
    p.product_id, p.product_name, p.category, p.sub_category, p.discontinued,
    r.rep_name, w.warehouse_name,
    o.quantity, o.unit_price, o.unit_cost, o.discount,
    o.gross_sales, o.discount_amount, o.net_sales, o.total_cost, o.profit, o.profit_margin_pct,
    o.shipping_cost, o.payment_method, o.ship_mode, o.order_status
FROM orders o
JOIN customers c   ON c.customer_id = o.customer_id
JOIN products p    ON p.product_id  = o.product_id
LEFT JOIN sales_reps r  ON r.rep_id = o.rep_id
LEFT JOIN warehouses w  ON w.warehouse_id = o.warehouse_id;

-- -----------------------------------------------------------------------------
-- vw_monthly_sales_summary: month-grain KPI rollup for dashboards
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_monthly_sales_summary AS
SELECT
    year_month,
    order_year,
    order_month,
    COUNT(DISTINCT order_id)               AS total_orders,
    COUNT(*)                                AS total_line_items,
    SUM(quantity)                           AS total_units_sold,
    ROUND(SUM(gross_sales)::numeric, 2)     AS gross_sales,
    ROUND(SUM(discount_amount)::numeric, 2) AS total_discount,
    ROUND(SUM(net_sales)::numeric, 2)       AS net_sales,
    ROUND(SUM(profit)::numeric, 2)          AS total_profit,
    ROUND(AVG(profit_margin_pct)::numeric, 2) AS avg_profit_margin_pct
FROM orders
GROUP BY year_month, order_year, order_month;

-- -----------------------------------------------------------------------------
-- vw_product_performance: per-product lifetime performance
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_product_performance AS
SELECT
    p.product_id, p.product_name, p.category, p.sub_category, p.discontinued,
    COUNT(o.line_seq)                        AS total_orders,
    SUM(o.quantity)                          AS total_units_sold,
    ROUND(SUM(o.net_sales)::numeric, 2)      AS total_net_sales,
    ROUND(SUM(o.profit)::numeric, 2)         AS total_profit,
    ROUND(AVG(o.profit_margin_pct)::numeric, 2) AS avg_profit_margin_pct,
    ROUND((SUM(o.profit) / NULLIF(SUM(o.net_sales), 0) * 100)::numeric, 2) AS blended_margin_pct
FROM products p
LEFT JOIN orders o ON o.product_id = p.product_id
GROUP BY p.product_id, p.product_name, p.category, p.sub_category, p.discontinued;

-- -----------------------------------------------------------------------------
-- vw_customer_value: RFM-style rollup per customer
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_customer_value AS
SELECT
    c.customer_id, c.customer_name, c.customer_type, c.region, c.country,
    COUNT(DISTINCT o.order_id)               AS total_orders,
    ROUND(SUM(o.net_sales)::numeric, 2)      AS lifetime_value,
    ROUND(SUM(o.profit)::numeric, 2)         AS lifetime_profit,
    ROUND(AVG(o.net_sales)::numeric, 2)      AS avg_order_value,
    MAX(o.order_date)                        AS last_order_date,
    MIN(o.order_date)                        AS first_order_date,
    (CURRENT_DATE - MAX(o.order_date))       AS days_since_last_order
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.customer_id
GROUP BY c.customer_id, c.customer_name, c.customer_type, c.region, c.country;

-- -----------------------------------------------------------------------------
-- vw_region_performance
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_region_performance AS
SELECT
    c.region,
    c.country,
    COUNT(DISTINCT o.order_id)          AS total_orders,
    COUNT(DISTINCT o.customer_id)       AS unique_customers,
    ROUND(SUM(o.net_sales)::numeric, 2) AS net_sales,
    ROUND(SUM(o.profit)::numeric, 2)    AS total_profit
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.region, c.country;

-- -----------------------------------------------------------------------------
-- vw_inventory_risk: products at risk of stockout given recent sell-through
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_inventory_risk AS
SELECT
    p.product_id, p.product_name, p.category, p.reorder_level, p.discontinued,
    COALESCE(SUM(o.quantity) FILTER (WHERE o.order_date >= CURRENT_DATE - INTERVAL '30 days'), 0) AS units_sold_last_30d,
    s.supplier_name, s.lead_time_days, s.reliability_score
FROM products p
LEFT JOIN orders o    ON o.product_id = p.product_id
LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
GROUP BY p.product_id, p.product_name, p.category, p.reorder_level, p.discontinued,
         s.supplier_name, s.lead_time_days, s.reliability_score;

COMMENT ON VIEW vw_order_details IS 'Fully denormalized order-line grain for SQL analytics.';
COMMENT ON VIEW vw_monthly_sales_summary IS 'Month-grain KPI rollup: orders, sales, discount, profit, margin.';
