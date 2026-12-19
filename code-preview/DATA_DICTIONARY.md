# Data Dictionary

All tables live in the `bi_platform` PostgreSQL database. Types below are the
actual live PostgreSQL types (extracted from `information_schema.columns`).

## `regions` (dimension)
| Column | Type | Description |
|---|---|---|
| region_id | integer (PK) | Surrogate key |
| region | varchar(50) | Continental/economic region (e.g. "Asia Pacific") |
| country | varchar(50) | Country within the region |

## `warehouses` (dimension)
| Column | Type | Description |
|---|---|---|
| warehouse_id | integer (PK) | Surrogate key |
| warehouse_name | varchar(120) | Distribution center name |
| region | varchar(50) | Region the warehouse serves |
| country | varchar(50) | Country the warehouse is located in |
| capacity_units | integer | Maximum unit throughput capacity |

## `suppliers` (dimension)
| Column | Type | Description |
|---|---|---|
| supplier_id | integer (PK) | Surrogate key |
| supplier_name | varchar(150) | Company name |
| supplier_country | varchar(80) | Country of origin |
| reliability_score | numeric(4,2) | 0–1 reliability rating (beta-distributed, skewed reliable) |
| lead_time_days | integer | Average days from order to delivery |

## `sales_reps` (dimension)
| Column | Type | Description |
|---|---|---|
| rep_id | integer (PK) | Surrogate key |
| rep_name | varchar(150) | Sales representative name |
| region | varchar(50) | Region covered |
| hire_date | date | Date hired |
| target_monthly_sales | numeric(12,2) | Monthly sales quota |

## `products` (dimension)
| Column | Type | Description |
|---|---|---|
| product_id | integer (PK) | Surrogate key |
| product_name | varchar(200) | Product display name |
| category | varchar(60) | Top-level category (Electronics, Furniture, etc.) |
| sub_category | varchar(60) | Category subdivision |
| unit_cost | numeric(12,2) | Cost to the business per unit |
| list_price | numeric(12,2) | Standard selling price per unit |
| supplier_id | integer (FK → suppliers) | Supplying vendor |
| reorder_level | integer | Inventory threshold that should trigger reorder |
| discontinued | boolean | Whether the product is still active |

## `customers` (dimension)
| Column | Type | Description |
|---|---|---|
| customer_id | integer (PK) | Surrogate key |
| customer_name | varchar(150) | Full name |
| email | varchar(150) | Contact email (nullable — some real-world records lack it) |
| customer_type | varchar(30) | Consumer / Corporate / Home Office / Small Business |
| region | varchar(50) | Home region |
| country | varchar(50) | Home country |
| city | varchar(100) | Home city |
| signup_date | date | Date the customer first registered |

## `orders` (fact table — grain: one row per order line item)
| Column | Type | Description |
|---|---|---|
| order_id | integer | Order identifier (multiple line items can share an order_id) |
| line_seq | serial (PK) | Unique line-item surrogate key |
| order_date | date | Date the order was placed |
| customer_id | integer (FK) | Purchasing customer |
| product_id | integer (FK) | Product purchased |
| rep_id | integer (FK) | Sales rep credited |
| warehouse_id | integer (FK) | Fulfilling warehouse |
| quantity | integer | Units purchased on this line |
| unit_price | numeric(12,2) | Price per unit at time of sale |
| unit_cost | numeric(12,2) | Cost per unit at time of sale |
| discount | numeric(5,4) | Discount rate applied (0–1) |
| gross_sales | numeric(14,2) | quantity × unit_price |
| discount_amount | numeric(14,2) | gross_sales × discount |
| net_sales | numeric(14,2) | gross_sales − discount_amount |
| total_cost | numeric(14,2) | quantity × unit_cost |
| profit | numeric(14,2) | net_sales − total_cost |
| profit_margin_pct | numeric(6,2) | profit / net_sales × 100 (0 if net_sales = 0) |
| shipping_cost | numeric(10,2) | Cost to ship this line item |
| payment_method | varchar(30) | Credit Card, UPI, PayPal, etc. |
| ship_mode | varchar(20) | Standard / Express / Same Day / Economy |
| order_status | varchar(20) | Delivered / Shipped / Cancelled / Returned |
| order_year / order_month / order_quarter | integer | Calendar features derived from order_date |
| order_day_of_week | varchar(15) | e.g. "Monday" |
| order_week | integer | ISO week number |
| is_weekend | boolean | True if order_date falls on Sat/Sun |
| is_holiday_season | boolean | True if order_month is Nov or Dec |
| year_month | varchar(7) | "YYYY-MM" — used for monthly rollups |

## `returns` (fact table)
| Column | Type | Description |
|---|---|---|
| return_id | integer (PK) | Surrogate key |
| order_id | integer | Originating order |
| product_id | integer (FK) | Returned product |
| return_date | date | Date of return |
| return_reason | varchar(100) | e.g. "Defective Product", "Wrong Item Shipped" |
| refund_amount | numeric(14,2) | Amount refunded |

## `shipping` (fact table)
| Column | Type | Description |
|---|---|---|
| shipping_id | integer (PK) | Surrogate key |
| order_id | integer | Associated order |
| warehouse_id | integer (FK) | Origin warehouse |
| ship_mode | varchar(20) | Shipping speed tier |
| transit_days | integer | Days in transit |
| carrier | varchar(50) | FedEx, UPS, DHL, USPS, BlueDart, Local Courier |

## Derived tables (populated by stored procedures)

### `discontinuation_candidates`
Written by `sp_flag_products_for_discontinuation()`. Products with negative
blended margin **and** fewer than 20 units sold in the trailing 90 days.

### `customer_segments`
Written by `sp_refresh_customer_segments()`. Rule-based RFM segmentation
(Champion / Loyal / At Risk / New / Regular) — a zero-dependency SQL-only
alternative to the K-Means clustering in `src/models/customer_segmentation.py`.

## Views
See [`database/sql/02_views.sql`](../database/sql/02_views.sql) for full
definitions of `vw_order_details`, `vw_monthly_sales_summary`,
`vw_product_performance`, `vw_customer_value`, `vw_region_performance`, and
`vw_inventory_risk`.
