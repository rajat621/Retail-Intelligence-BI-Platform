-- =============================================================================
-- 03_procedures_functions.sql
-- Stored procedures & functions for reusable server-side business logic.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- FUNCTION: fn_customer_ltv(customer_id) -> numeric
-- Returns lifetime net sales value for a single customer.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_customer_ltv(p_customer_id INTEGER)
RETURNS NUMERIC AS $$
DECLARE
    v_ltv NUMERIC;
BEGIN
    SELECT COALESCE(SUM(net_sales), 0) INTO v_ltv
    FROM orders
    WHERE customer_id = p_customer_id;

    RETURN v_ltv;
END;
$$ LANGUAGE plpgsql STABLE;

-- -----------------------------------------------------------------------------
-- FUNCTION: fn_product_margin_pct(product_id) -> numeric
-- Blended profit margin percentage for a single product across all sales.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_product_margin_pct(p_product_id INTEGER)
RETURNS NUMERIC AS $$
DECLARE
    v_margin NUMERIC;
BEGIN
    SELECT ROUND((SUM(profit) / NULLIF(SUM(net_sales), 0) * 100)::numeric, 2)
    INTO v_margin
    FROM orders
    WHERE product_id = p_product_id;

    RETURN COALESCE(v_margin, 0);
END;
$$ LANGUAGE plpgsql STABLE;

-- -----------------------------------------------------------------------------
-- PROCEDURE: sp_flag_products_for_discontinuation
-- Business rule: flag products with negative blended margin AND low sales
-- volume over the trailing 90 days as discontinuation candidates.
-- Writes results into a dedicated table rather than mutating `products`
-- directly, so the flagging run is auditable and reversible.
-- -----------------------------------------------------------------------------
DROP TABLE IF EXISTS discontinuation_candidates;
CREATE TABLE discontinuation_candidates (
    product_id      INTEGER PRIMARY KEY REFERENCES products(product_id),
    product_name    VARCHAR(200),
    blended_margin_pct NUMERIC(6,2),
    units_sold_90d  INTEGER,
    flagged_at      TIMESTAMP DEFAULT NOW()
);

CREATE OR REPLACE PROCEDURE sp_flag_products_for_discontinuation()
LANGUAGE plpgsql AS $$
BEGIN
    TRUNCATE discontinuation_candidates;

    INSERT INTO discontinuation_candidates (product_id, product_name, blended_margin_pct, units_sold_90d)
    SELECT
        p.product_id,
        p.product_name,
        ROUND((SUM(o.profit) / NULLIF(SUM(o.net_sales), 0) * 100)::numeric, 2) AS blended_margin_pct,
        COALESCE(SUM(o.quantity) FILTER (WHERE o.order_date >= CURRENT_DATE - INTERVAL '90 days'), 0) AS units_sold_90d
    FROM products p
    JOIN orders o ON o.product_id = p.product_id
    GROUP BY p.product_id, p.product_name
    HAVING ROUND((SUM(o.profit) / NULLIF(SUM(o.net_sales), 0) * 100)::numeric, 2) < 0
       AND COALESCE(SUM(o.quantity) FILTER (WHERE o.order_date >= CURRENT_DATE - INTERVAL '90 days'), 0) < 20;

    RAISE NOTICE 'Flagged % products for discontinuation review.', (SELECT COUNT(*) FROM discontinuation_candidates);
END;
$$;

-- -----------------------------------------------------------------------------
-- PROCEDURE: sp_refresh_customer_segments
-- Simple rule-based RFM segmentation, refreshed on demand. (K-Means, the
-- statistical alternative, lives in src/models/customer_segmentation.py —
-- this procedure gives BI tools a zero-dependency fallback segmentation.)
-- -----------------------------------------------------------------------------
DROP TABLE IF EXISTS customer_segments;
CREATE TABLE customer_segments (
    customer_id     INTEGER PRIMARY KEY REFERENCES customers(customer_id),
    recency_days    INTEGER,
    frequency       INTEGER,
    monetary        NUMERIC(14,2),
    segment         VARCHAR(30),
    refreshed_at    TIMESTAMP DEFAULT NOW()
);

CREATE OR REPLACE PROCEDURE sp_refresh_customer_segments()
LANGUAGE plpgsql AS $$
BEGIN
    TRUNCATE customer_segments;

    INSERT INTO customer_segments (customer_id, recency_days, frequency, monetary, segment)
    SELECT
        c.customer_id,
        (CURRENT_DATE - MAX(o.order_date)) AS recency_days,
        COUNT(DISTINCT o.order_id) AS frequency,
        SUM(o.net_sales) AS monetary,
        CASE
            WHEN (CURRENT_DATE - MAX(o.order_date)) <= 90 AND COUNT(DISTINCT o.order_id) >= 10 AND SUM(o.net_sales) >= 2000 THEN 'Champion'
            WHEN (CURRENT_DATE - MAX(o.order_date)) <= 180 AND COUNT(DISTINCT o.order_id) >= 5 THEN 'Loyal'
            WHEN (CURRENT_DATE - MAX(o.order_date)) > 365 THEN 'At Risk'
            WHEN COUNT(DISTINCT o.order_id) = 1 THEN 'New'
            ELSE 'Regular'
        END AS segment
    FROM customers c
    JOIN orders o ON o.customer_id = c.customer_id
    GROUP BY c.customer_id;

    RAISE NOTICE 'Refreshed segments for % customers.', (SELECT COUNT(*) FROM customer_segments);
END;
$$;

-- -----------------------------------------------------------------------------
-- Execute both procedures once so the derived tables are populated for
-- downstream BI tools immediately after schema/data setup.
-- -----------------------------------------------------------------------------
CALL sp_flag_products_for_discontinuation();
CALL sp_refresh_customer_segments();
