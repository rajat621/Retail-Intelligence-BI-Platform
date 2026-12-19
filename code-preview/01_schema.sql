-- =============================================================================
-- AI-Powered BI & Sales Analytics Platform
-- 01_schema.sql
-- Core relational schema: dimension tables + orders fact table
-- =============================================================================

DROP TABLE IF EXISTS returns CASCADE;
DROP TABLE IF EXISTS shipping CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS customers CASCADE;
DROP TABLE IF EXISTS sales_reps CASCADE;
DROP TABLE IF EXISTS suppliers CASCADE;
DROP TABLE IF EXISTS warehouses CASCADE;
DROP TABLE IF EXISTS regions CASCADE;

-- -----------------------------------------------------------------------------
-- Dimension: regions
-- -----------------------------------------------------------------------------
CREATE TABLE regions (
    region_id   INTEGER PRIMARY KEY,
    region      VARCHAR(50) NOT NULL,
    country     VARCHAR(50) NOT NULL
);

-- -----------------------------------------------------------------------------
-- Dimension: warehouses
-- -----------------------------------------------------------------------------
CREATE TABLE warehouses (
    warehouse_id    INTEGER PRIMARY KEY,
    warehouse_name  VARCHAR(120) NOT NULL,
    region          VARCHAR(50) NOT NULL,
    country         VARCHAR(50) NOT NULL,
    capacity_units  INTEGER NOT NULL CHECK (capacity_units > 0)
);

-- -----------------------------------------------------------------------------
-- Dimension: suppliers
-- -----------------------------------------------------------------------------
CREATE TABLE suppliers (
    supplier_id         INTEGER PRIMARY KEY,
    supplier_name       VARCHAR(150) NOT NULL,
    supplier_country    VARCHAR(80),
    reliability_score   NUMERIC(4,2) CHECK (reliability_score BETWEEN 0 AND 1),
    lead_time_days      INTEGER CHECK (lead_time_days >= 0)
);

-- -----------------------------------------------------------------------------
-- Dimension: sales_reps
-- -----------------------------------------------------------------------------
CREATE TABLE sales_reps (
    rep_id                INTEGER PRIMARY KEY,
    rep_name              VARCHAR(150) NOT NULL,
    region                VARCHAR(50) NOT NULL,
    hire_date             DATE NOT NULL,
    target_monthly_sales  NUMERIC(12,2) CHECK (target_monthly_sales >= 0)
);

-- -----------------------------------------------------------------------------
-- Dimension: products
-- -----------------------------------------------------------------------------
CREATE TABLE products (
    product_id      INTEGER PRIMARY KEY,
    product_name    VARCHAR(200) NOT NULL,
    category        VARCHAR(60) NOT NULL,
    sub_category    VARCHAR(60) NOT NULL,
    unit_cost       NUMERIC(12,2) NOT NULL CHECK (unit_cost >= 0),
    list_price      NUMERIC(12,2) NOT NULL CHECK (list_price >= 0),
    supplier_id     INTEGER REFERENCES suppliers(supplier_id),
    reorder_level   INTEGER DEFAULT 20,
    discontinued    BOOLEAN DEFAULT FALSE
);

-- -----------------------------------------------------------------------------
-- Dimension: customers
-- -----------------------------------------------------------------------------
CREATE TABLE customers (
    customer_id     INTEGER PRIMARY KEY,
    customer_name   VARCHAR(150) NOT NULL,
    email           VARCHAR(150),
    customer_type   VARCHAR(30) NOT NULL DEFAULT 'Consumer',
    region          VARCHAR(50) NOT NULL,
    country         VARCHAR(50) NOT NULL,
    city            VARCHAR(100),
    signup_date     DATE NOT NULL
);

-- -----------------------------------------------------------------------------
-- Fact: orders  (cleaned, analysis-ready grain: one row per order line item)
-- -----------------------------------------------------------------------------
CREATE TABLE orders (
    order_id            INTEGER NOT NULL,
    line_seq            SERIAL,
    order_date          DATE NOT NULL,
    customer_id         INTEGER NOT NULL REFERENCES customers(customer_id),
    product_id          INTEGER NOT NULL REFERENCES products(product_id),
    rep_id              INTEGER REFERENCES sales_reps(rep_id),
    warehouse_id        INTEGER REFERENCES warehouses(warehouse_id),
    quantity            INTEGER NOT NULL CHECK (quantity > 0),
    unit_price          NUMERIC(12,2) NOT NULL,
    unit_cost           NUMERIC(12,2) NOT NULL,
    discount            NUMERIC(5,4) NOT NULL DEFAULT 0 CHECK (discount BETWEEN 0 AND 1),
    gross_sales         NUMERIC(14,2) NOT NULL,
    discount_amount     NUMERIC(14,2) NOT NULL,
    net_sales           NUMERIC(14,2) NOT NULL,
    total_cost           NUMERIC(14,2) NOT NULL,
    profit              NUMERIC(14,2) NOT NULL,
    profit_margin_pct   NUMERIC(6,2),
    shipping_cost       NUMERIC(10,2),
    payment_method      VARCHAR(30),
    ship_mode           VARCHAR(20),
    order_status        VARCHAR(20),
    order_year           INTEGER,
    order_month           INTEGER,
    order_quarter          INTEGER,
    order_day_of_week      VARCHAR(15),
    order_week             INTEGER,
    is_weekend             BOOLEAN,
    is_holiday_season      BOOLEAN,
    year_month             VARCHAR(7),
    PRIMARY KEY (line_seq)
);

-- -----------------------------------------------------------------------------
-- returns
-- -----------------------------------------------------------------------------
CREATE TABLE returns (
    return_id       INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL,
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    return_date     DATE NOT NULL,
    return_reason   VARCHAR(100),
    refund_amount   NUMERIC(14,2)
);

-- -----------------------------------------------------------------------------
-- shipping
-- -----------------------------------------------------------------------------
CREATE TABLE shipping (
    shipping_id     INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL,
    warehouse_id    INTEGER REFERENCES warehouses(warehouse_id),
    ship_mode       VARCHAR(20),
    transit_days    INTEGER CHECK (transit_days >= 0),
    carrier         VARCHAR(50)
);

-- -----------------------------------------------------------------------------
-- Indexes for common analytical access patterns
-- -----------------------------------------------------------------------------
CREATE INDEX idx_orders_order_date      ON orders(order_date);
CREATE INDEX idx_orders_customer_id     ON orders(customer_id);
CREATE INDEX idx_orders_product_id      ON orders(product_id);
CREATE INDEX idx_orders_rep_id          ON orders(rep_id);
CREATE INDEX idx_orders_warehouse_id    ON orders(warehouse_id);
CREATE INDEX idx_orders_year_month      ON orders(year_month);
CREATE INDEX idx_orders_status          ON orders(order_status);
CREATE INDEX idx_products_category      ON products(category);
CREATE INDEX idx_customers_region       ON customers(region);
CREATE INDEX idx_returns_order_id       ON returns(order_id);
CREATE INDEX idx_shipping_order_id      ON shipping(order_id);

COMMENT ON TABLE orders IS 'Fact table: one row per order line item, cleaned & feature-engineered.';
COMMENT ON COLUMN orders.profit_margin_pct IS 'profit / net_sales * 100, guards against divide-by-zero at ETL time.';
