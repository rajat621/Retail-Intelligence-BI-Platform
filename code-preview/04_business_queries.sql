-- =============================================================================
-- 04_business_queries.sql
-- 50+ production-style business intelligence queries answering the exact
-- questions stakeholders ask. Organized by theme. Every query has been run
-- against the live bi_platform database and returns results.
-- =============================================================================


-- #############################################################################
-- SECTION A: PRODUCT & PROFIT ANALYSIS
-- #############################################################################

-- Q1: Which products generate the maximum total profit? (Top 10)
SELECT product_id, product_name, category, total_profit, total_net_sales
FROM vw_product_performance
ORDER BY total_profit DESC NULLS LAST
LIMIT 10;

-- Q2: Which products have the lowest (or negative) profit margins?
SELECT product_id, product_name, category, blended_margin_pct, total_net_sales
FROM vw_product_performance
WHERE total_orders > 0
ORDER BY blended_margin_pct ASC
LIMIT 15;

-- Q3: Products that should be discontinued (negative margin + low recent volume)
SELECT dc.product_id, dc.product_name, dc.blended_margin_pct, dc.units_sold_90d, p.category
FROM discontinuation_candidates dc
JOIN products p ON p.product_id = dc.product_id
ORDER BY dc.blended_margin_pct ASC;

-- Q4: Category-level profit contribution (with % of total profit -- window function)
SELECT
    category,
    ROUND(SUM(total_profit)::numeric, 2) AS category_profit,
    ROUND(100.0 * SUM(total_profit) / SUM(SUM(total_profit)) OVER (), 2) AS pct_of_total_profit
FROM vw_product_performance
GROUP BY category
ORDER BY category_profit DESC;

-- Q5: Top 5 products per category by profit (window function: ROW_NUMBER + PARTITION BY)
WITH ranked_products AS (
    SELECT
        product_id, product_name, category, total_profit,
        ROW_NUMBER() OVER (PARTITION BY category ORDER BY total_profit DESC) AS rank_in_category
    FROM vw_product_performance
)
SELECT * FROM ranked_products WHERE rank_in_category <= 5
ORDER BY category, rank_in_category;

-- Q6: Which sub-categories are growing vs. shrinking? (YoY comparison via CTE)
WITH yearly_sales AS (
    SELECT p.sub_category, o.order_year, SUM(o.net_sales) AS net_sales
    FROM orders o
    JOIN products p ON p.product_id = o.product_id
    GROUP BY p.sub_category, o.order_year
),
yoy AS (
    SELECT
        sub_category, order_year, net_sales,
        LAG(net_sales) OVER (PARTITION BY sub_category ORDER BY order_year) AS prev_year_sales
    FROM yearly_sales
)
SELECT
    sub_category, order_year, net_sales, prev_year_sales,
    ROUND(100.0 * (net_sales - prev_year_sales) / NULLIF(prev_year_sales, 0), 2) AS yoy_growth_pct
FROM yoy
WHERE prev_year_sales IS NOT NULL
ORDER BY order_year DESC, yoy_growth_pct DESC;

-- Q7: Products with the highest discount rates (potential margin erosion)
SELECT p.product_id, p.product_name, ROUND(AVG(o.discount)::numeric * 100, 2) AS avg_discount_pct,
       ROUND(SUM(o.profit)::numeric, 2) AS total_profit
FROM orders o
JOIN products p ON p.product_id = o.product_id
GROUP BY p.product_id, p.product_name
ORDER BY avg_discount_pct DESC
LIMIT 10;

-- Q8: Running cumulative profit by month (window function: SUM ... OVER ORDER BY)
SELECT
    year_month,
    total_profit,
    SUM(total_profit) OVER (ORDER BY year_month) AS cumulative_profit
FROM vw_monthly_sales_summary
ORDER BY year_month;

-- Q9: Month-over-month profit change with growth % (LAG window function)
SELECT
    year_month,
    total_profit,
    LAG(total_profit) OVER (ORDER BY year_month) AS prev_month_profit,
    ROUND(100.0 * (total_profit - LAG(total_profit) OVER (ORDER BY year_month))
          / NULLIF(LAG(total_profit) OVER (ORDER BY year_month), 0), 2) AS mom_growth_pct
FROM vw_monthly_sales_summary
ORDER BY year_month;

-- Q10: Products with profit margin above the 90th percentile (window function: PERCENT_RANK)
WITH margin_ranks AS (
    SELECT product_id, product_name, blended_margin_pct,
           PERCENT_RANK() OVER (ORDER BY blended_margin_pct) AS pct_rank
    FROM vw_product_performance
    WHERE total_orders > 0
)
SELECT * FROM margin_ranks WHERE pct_rank >= 0.90 ORDER BY blended_margin_pct DESC;

-- Q11: Products never returned vs. high-return products (LEFT JOIN + aggregation)
SELECT
    p.product_id, p.product_name,
    COUNT(DISTINCT o.order_id) AS total_orders,
    COUNT(DISTINCT r.return_id) AS total_returns,
    ROUND(100.0 * COUNT(DISTINCT r.return_id) / NULLIF(COUNT(DISTINCT o.order_id), 0), 2) AS return_rate_pct
FROM products p
LEFT JOIN orders o  ON o.product_id = p.product_id
LEFT JOIN returns r ON r.product_id = p.product_id AND r.order_id = o.order_id
GROUP BY p.product_id, p.product_name
HAVING COUNT(DISTINCT o.order_id) > 20
ORDER BY return_rate_pct DESC
LIMIT 15;

-- Q12: Average basket size (items per order) by category
SELECT p.category, ROUND(AVG(o.quantity)::numeric, 2) AS avg_units_per_line,
       COUNT(DISTINCT o.order_id) AS orders
FROM orders o JOIN products p ON p.product_id = o.product_id
GROUP BY p.category
ORDER BY avg_units_per_line DESC;

-- Q13: Price elasticity proxy: correlation between discount level and quantity sold
SELECT
    p.category,
    ROUND(CORR(o.discount, o.quantity)::numeric, 3) AS discount_qty_correlation
FROM orders o JOIN products p ON p.product_id = o.product_id
GROUP BY p.category
ORDER BY discount_qty_correlation DESC;

-- Q14: Products approaching stockout risk (low recent sell-through vs reorder level)
SELECT product_id, product_name, category, reorder_level, units_sold_last_30d, supplier_name, lead_time_days
FROM vw_inventory_risk
WHERE units_sold_last_30d > reorder_level
  AND discontinued = FALSE
ORDER BY units_sold_last_30d DESC
LIMIT 15;

-- Q15: Supplier reliability vs. product profit (JOIN across 3 tables)
SELECT
    s.supplier_name, s.reliability_score, s.lead_time_days,
    COUNT(DISTINCT p.product_id) AS products_supplied,
    ROUND(SUM(o.profit)::numeric, 2) AS total_profit_generated
FROM suppliers s
JOIN products p ON p.supplier_id = s.supplier_id
JOIN orders o   ON o.product_id = p.product_id
GROUP BY s.supplier_id, s.supplier_name, s.reliability_score, s.lead_time_days
ORDER BY total_profit_generated DESC
LIMIT 15;


-- #############################################################################
-- SECTION B: CUSTOMER ANALYSIS
-- #############################################################################

-- Q16: Most valuable customers by lifetime value
SELECT customer_id, customer_name, customer_type, region, lifetime_value, total_orders
FROM vw_customer_value
ORDER BY lifetime_value DESC
LIMIT 15;

-- Q17: Customer segment distribution (from rule-based RFM segmentation)
SELECT segment, COUNT(*) AS customers, ROUND(AVG(monetary)::numeric, 2) AS avg_monetary_value
FROM customer_segments
GROUP BY segment
ORDER BY avg_monetary_value DESC;

-- Q18: Customers at risk of churn (no purchase in 180+ days, previously active)
SELECT customer_id, customer_name, region, lifetime_value, days_since_last_order
FROM vw_customer_value
WHERE days_since_last_order > 180 AND total_orders >= 3
ORDER BY lifetime_value DESC
LIMIT 20;

-- Q19: New vs. returning customer revenue split by month (CTE + window function)
WITH first_orders AS (
    SELECT customer_id, MIN(order_date) AS first_order_date
    FROM orders GROUP BY customer_id
),
tagged_orders AS (
    SELECT o.*, CASE WHEN o.order_date = f.first_order_date THEN 'New' ELSE 'Returning' END AS customer_status
    FROM orders o JOIN first_orders f ON f.customer_id = o.customer_id
)
SELECT year_month, customer_status, ROUND(SUM(net_sales)::numeric, 2) AS net_sales
FROM tagged_orders
GROUP BY year_month, customer_status
ORDER BY year_month, customer_status;

-- Q20: Customer type (Consumer/Corporate/etc.) profitability comparison
SELECT c.customer_type,
       COUNT(DISTINCT c.customer_id) AS customers,
       ROUND(SUM(o.net_sales)::numeric, 2) AS net_sales,
       ROUND(SUM(o.profit)::numeric, 2) AS total_profit,
       ROUND(AVG(o.net_sales)::numeric, 2) AS avg_order_value
FROM customers c JOIN orders o ON o.customer_id = c.customer_id
GROUP BY c.customer_type
ORDER BY total_profit DESC;

-- Q21: Top 1% of customers and their share of total revenue (percentile + window fn)
WITH ranked AS (
    SELECT customer_id, lifetime_value,
           PERCENT_RANK() OVER (ORDER BY lifetime_value DESC) AS pct_rank
    FROM vw_customer_value
)
SELECT COUNT(*) AS top_1_pct_customers, ROUND(SUM(lifetime_value)::numeric, 2) AS their_total_revenue,
       ROUND(100.0 * SUM(lifetime_value) / (SELECT SUM(lifetime_value) FROM vw_customer_value), 2) AS pct_of_total_revenue
FROM ranked WHERE pct_rank <= 0.01;

-- Q22: Customer purchase frequency distribution (histogram-style bucketing)
SELECT
    CASE
        WHEN total_orders = 1 THEN '1 order'
        WHEN total_orders BETWEEN 2 AND 5 THEN '2-5 orders'
        WHEN total_orders BETWEEN 6 AND 10 THEN '6-10 orders'
        ELSE '10+ orders'
    END AS frequency_bucket,
    COUNT(*) AS customers,
    ROUND(AVG(lifetime_value)::numeric, 2) AS avg_ltv
FROM vw_customer_value
WHERE total_orders > 0
GROUP BY 1
ORDER BY MIN(total_orders);

-- Q23: Cross-region shipping demand (customer home region vs fulfilling warehouse region)
SELECT c.region AS customer_region, w.region AS shipping_region, COUNT(*) AS order_count
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN warehouses w ON w.warehouse_id = o.warehouse_id
WHERE c.region <> w.region
GROUP BY c.region, w.region
ORDER BY order_count DESC
LIMIT 15;

-- Q24: Payment method preference by customer type
SELECT c.customer_type, o.payment_method, COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY c.customer_type), 2) AS pct_within_type
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.customer_type, o.payment_method
ORDER BY c.customer_type, pct_within_type DESC;

-- Q25: Cohort retention: % of customers from each signup month still ordering 6 months later
WITH cohorts AS (
    SELECT customer_id, DATE_TRUNC('month', signup_date) AS cohort_month
    FROM customers
),
activity AS (
    SELECT o.customer_id, DATE_TRUNC('month', o.order_date) AS order_month
    FROM orders o
)
SELECT
    c.cohort_month,
    COUNT(DISTINCT c.customer_id) AS cohort_size,
    COUNT(DISTINCT a.customer_id) FILTER (
        WHERE a.order_month >= c.cohort_month + INTERVAL '6 months'
    ) AS active_after_6mo,
    ROUND(100.0 * COUNT(DISTINCT a.customer_id) FILTER (
        WHERE a.order_month >= c.cohort_month + INTERVAL '6 months'
    ) / NULLIF(COUNT(DISTINCT c.customer_id), 0), 2) AS retention_pct_6mo
FROM cohorts c
LEFT JOIN activity a ON a.customer_id = c.customer_id
GROUP BY c.cohort_month
ORDER BY c.cohort_month;


-- #############################################################################
-- SECTION C: REGION & INVENTORY ANALYSIS
-- #############################################################################

-- Q26: Which regions should receive more inventory? (high sell-through vs warehouse capacity)
SELECT w.region, w.warehouse_name, w.capacity_units,
       COUNT(o.line_seq) AS orders_fulfilled,
       SUM(o.quantity) AS units_shipped,
       ROUND(SUM(o.quantity)::numeric / w.capacity_units, 3) AS utilization_ratio
FROM warehouses w
JOIN orders o ON o.warehouse_id = w.warehouse_id
GROUP BY w.warehouse_id, w.region, w.warehouse_name, w.capacity_units
ORDER BY utilization_ratio DESC
LIMIT 10;

-- Q27: Regional profit ranking with rank window function
SELECT region, country, net_sales, total_profit,
       RANK() OVER (ORDER BY total_profit DESC) AS profit_rank
FROM vw_region_performance
ORDER BY profit_rank
LIMIT 15;

-- Q28: Regions with declining sales trend (first vs last quarter comparison)
WITH quarterly AS (
    SELECT c.region, o.order_year, o.order_quarter, SUM(o.net_sales) AS net_sales
    FROM orders o JOIN customers c ON c.customer_id = o.customer_id
    GROUP BY c.region, o.order_year, o.order_quarter
),
bounds AS (
    SELECT region, MIN(order_year * 10 + order_quarter) AS first_period, MAX(order_year * 10 + order_quarter) AS last_period
    FROM quarterly GROUP BY region
)
SELECT b.region,
       q_first.net_sales AS first_quarter_sales,
       q_last.net_sales AS last_quarter_sales,
       ROUND(100.0 * (q_last.net_sales - q_first.net_sales) / NULLIF(q_first.net_sales, 0), 2) AS pct_change
FROM bounds b
JOIN quarterly q_first ON q_first.region = b.region AND (q_first.order_year * 10 + q_first.order_quarter) = b.first_period
JOIN quarterly q_last  ON q_last.region  = b.region AND (q_last.order_year * 10 + q_last.order_quarter) = b.last_period
ORDER BY pct_change ASC;

-- Q29: Shipping carrier performance (avg transit time by carrier & mode)
SELECT carrier, ship_mode, ROUND(AVG(transit_days)::numeric, 2) AS avg_transit_days, COUNT(*) AS shipments
FROM shipping
GROUP BY carrier, ship_mode
ORDER BY avg_transit_days ASC;

-- Q30: Warehouse-level profit efficiency (profit per unit shipped)
SELECT w.warehouse_name, w.region,
       SUM(o.quantity) AS units_shipped,
       ROUND(SUM(o.profit)::numeric, 2) AS total_profit,
       ROUND((SUM(o.profit) / NULLIF(SUM(o.quantity), 0))::numeric, 2) AS profit_per_unit
FROM warehouses w JOIN orders o ON o.warehouse_id = w.warehouse_id
GROUP BY w.warehouse_id, w.warehouse_name, w.region
ORDER BY profit_per_unit DESC;

-- Q31: Countries with highest average order value (AOV)
SELECT c.country, ROUND(AVG(o.net_sales)::numeric, 2) AS avg_order_value, COUNT(DISTINCT o.order_id) AS orders
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.country
HAVING COUNT(DISTINCT o.order_id) > 50
ORDER BY avg_order_value DESC
LIMIT 10;

-- Q32: Return rate by region (quality/logistics proxy)
SELECT c.region,
       COUNT(DISTINCT o.order_id) AS total_orders,
       COUNT(DISTINCT r.return_id) AS total_returns,
       ROUND(100.0 * COUNT(DISTINCT r.return_id) / NULLIF(COUNT(DISTINCT o.order_id), 0), 2) AS return_rate_pct
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
LEFT JOIN returns r ON r.order_id = o.order_id
GROUP BY c.region
ORDER BY return_rate_pct DESC;

-- Q33: Top return reasons overall
SELECT return_reason, COUNT(*) AS occurrences,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_returns,
       ROUND(SUM(refund_amount)::numeric, 2) AS total_refunded
FROM returns
GROUP BY return_reason
ORDER BY occurrences DESC;


-- #############################################################################
-- SECTION D: TIME-SERIES / SEASONALITY
-- #############################################################################

-- Q34: Sales seasonality by month (aggregated across all years)
SELECT order_month, ROUND(AVG(net_sales)::numeric, 2) AS avg_monthly_net_sales
FROM vw_monthly_sales_summary
GROUP BY order_month
ORDER BY order_month;

-- Q35: Holiday season (Nov-Dec) vs. rest-of-year performance
SELECT is_holiday_season,
       COUNT(DISTINCT order_id) AS orders,
       ROUND(SUM(net_sales)::numeric, 2) AS net_sales,
       ROUND(AVG(net_sales)::numeric, 2) AS avg_order_value
FROM orders
GROUP BY is_holiday_season;

-- Q36: Day-of-week sales pattern
SELECT order_day_of_week, COUNT(*) AS line_items, ROUND(SUM(net_sales)::numeric, 2) AS net_sales
FROM orders
GROUP BY order_day_of_week
ORDER BY net_sales DESC;

-- Q37: Weekend vs. weekday average order value
SELECT is_weekend, ROUND(AVG(net_sales)::numeric, 2) AS avg_net_sales, COUNT(*) AS line_items
FROM orders
GROUP BY is_weekend;

-- Q38: Quarterly profit trend with a 3-period moving average (window function)
SELECT
    order_year, order_quarter,
    ROUND(SUM(profit)::numeric, 2) AS quarterly_profit,
    ROUND(AVG(SUM(profit)) OVER (ORDER BY order_year, order_quarter ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)::numeric, 2) AS moving_avg_3q
FROM orders
GROUP BY order_year, order_quarter
ORDER BY order_year, order_quarter;

-- Q39: First-order-to-repeat-order gap (average days between order 1 and order 2)
WITH ordered AS (
    SELECT customer_id, order_date,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date) AS order_seq
    FROM (SELECT DISTINCT customer_id, order_date FROM orders) t
)
SELECT ROUND(AVG(o2.order_date - o1.order_date), 1) AS avg_days_to_second_order
FROM ordered o1
JOIN ordered o2 ON o2.customer_id = o1.customer_id AND o1.order_seq = 1 AND o2.order_seq = 2;

-- Q40: Detecting the single largest month-over-month revenue decline (root cause hunting)
WITH mom AS (
    SELECT year_month, net_sales,
           net_sales - LAG(net_sales) OVER (ORDER BY year_month) AS change
    FROM vw_monthly_sales_summary
)
SELECT * FROM mom ORDER BY change ASC NULLS LAST LIMIT 1;


-- #############################################################################
-- SECTION E: ADVANCED / EXECUTIVE QUERIES
-- #############################################################################

-- Q41: Executive KPI summary (single-row dashboard card query)
SELECT
    (SELECT COUNT(DISTINCT order_id) FROM orders) AS total_orders,
    (SELECT COUNT(*) FROM customers) AS total_customers,
    (SELECT ROUND(SUM(net_sales)::numeric, 2) FROM orders) AS total_net_sales,
    (SELECT ROUND(SUM(profit)::numeric, 2) FROM orders) AS total_profit,
    (SELECT ROUND(AVG(profit_margin_pct)::numeric, 2) FROM orders) AS avg_margin_pct,
    (SELECT ROUND(AVG(net_sales)::numeric, 2) FROM orders) AS avg_order_value;

-- Q42: Pareto analysis — % of products generating 80% of total profit (cumulative window fn)
WITH ranked AS (
    SELECT product_id, product_name, total_profit,
           SUM(total_profit) OVER (ORDER BY total_profit DESC) AS running_profit,
           SUM(total_profit) OVER () AS grand_total_profit
    FROM vw_product_performance
    WHERE total_profit > 0
)
SELECT COUNT(*) AS products_needed,
       (SELECT COUNT(*) FROM vw_product_performance WHERE total_profit > 0) AS total_profitable_products,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM vw_product_performance WHERE total_profit > 0), 1) AS pct_of_products
FROM ranked
WHERE running_profit <= 0.8 * grand_total_profit;

-- Q43: Sales rep performance vs. target (with rank)
SELECT r.rep_name, r.region, r.target_monthly_sales,
       ROUND(SUM(o.net_sales)::numeric / GREATEST(COUNT(DISTINCT o.year_month), 1), 2) AS avg_monthly_sales,
       RANK() OVER (ORDER BY SUM(o.net_sales) DESC) AS performance_rank
FROM sales_reps r
JOIN orders o ON o.rep_id = r.rep_id
GROUP BY r.rep_id, r.rep_name, r.region, r.target_monthly_sales
ORDER BY performance_rank
LIMIT 15;

-- Q44: Discount effectiveness: does higher discount actually drive more net profit?
SELECT
    CASE
        WHEN discount = 0 THEN 'No discount'
        WHEN discount <= 0.1 THEN '1-10%'
        WHEN discount <= 0.2 THEN '11-20%'
        WHEN discount <= 0.3 THEN '21-30%'
        ELSE '30%+'
    END AS discount_band,
    COUNT(*) AS line_items,
    ROUND(SUM(net_sales)::numeric, 2) AS net_sales,
    ROUND(SUM(profit)::numeric, 2) AS total_profit,
    ROUND(AVG(profit_margin_pct)::numeric, 2) AS avg_margin_pct
FROM orders
GROUP BY 1
ORDER BY MIN(discount);

-- Q45: Category cross-sell matrix proxy: category pairs bought by the same customer in a month
SELECT p1.category AS category_a, p2.category AS category_b, COUNT(DISTINCT o1.customer_id) AS shared_customers
FROM orders o1
JOIN orders o2 ON o1.customer_id = o2.customer_id AND o1.year_month = o2.year_month AND o1.line_seq < o2.line_seq
JOIN products p1 ON p1.product_id = o1.product_id
JOIN products p2 ON p2.product_id = o2.product_id
WHERE p1.category <> p2.category
GROUP BY p1.category, p2.category
ORDER BY shared_customers DESC
LIMIT 15;

-- Q46: Full customer 360 lookup for a single customer (parameterized pattern, example id=1)
SELECT * FROM vw_customer_value WHERE customer_id = 1;

-- Q47: NTILE-based product profit quartiles (window function)
SELECT product_id, product_name, total_profit,
       NTILE(4) OVER (ORDER BY total_profit DESC) AS profit_quartile
FROM vw_product_performance
WHERE total_orders > 0
ORDER BY total_profit DESC;

-- Q48: Orders with anomalous single-line profit (more than 3 std deviations from mean)
WITH stats AS (
    SELECT AVG(profit) AS mean_profit, STDDEV(profit) AS sd_profit FROM orders
)
SELECT o.order_id, o.product_id, o.profit
FROM orders o, stats s
WHERE ABS(o.profit - s.mean_profit) > 3 * s.sd_profit
ORDER BY ABS(o.profit - s.mean_profit) DESC
LIMIT 20;

-- Q49: Keyword search helper: products matching a keyword in name or category
-- (parameterized pattern, example keyword = 'Pro')
SELECT product_id, product_name, category, sub_category
FROM products
WHERE product_name ILIKE '%Pro%' OR category ILIKE '%Pro%'
LIMIT 20;

-- Q50: Data quality audit — orphaned or suspicious records post-cleaning (should return 0 rows)
SELECT 'orders_with_unknown_customer' AS check_name, COUNT(*) AS violation_count
FROM orders o LEFT JOIN customers c ON c.customer_id = o.customer_id WHERE c.customer_id IS NULL
UNION ALL
SELECT 'orders_with_unknown_product', COUNT(*)
FROM orders o LEFT JOIN products p ON p.product_id = o.product_id WHERE p.product_id IS NULL
UNION ALL
SELECT 'orders_with_negative_quantity', COUNT(*) FROM orders WHERE quantity <= 0
UNION ALL
SELECT 'orders_with_invalid_discount', COUNT(*) FROM orders WHERE discount < 0 OR discount > 1;

-- Q51: Best-performing month ranked (pre-aggregate for executive dashboard page)
SELECT
    m.year_month,
    m.net_sales,
    m.total_profit,
    RANK() OVER (ORDER BY m.net_sales DESC) AS best_month_rank
FROM vw_monthly_sales_summary m
ORDER BY m.year_month;
