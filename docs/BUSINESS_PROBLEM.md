# Business problem and scope

Retail data is often spread across orders, products, customers, sales teams, shipping and returns. This project brings those tables into one reproducible workflow to answer business questions using SQL, statistics, visual analytics and machine learning.

| User | Typical analytical question |
|---|---|
| Sales manager | Which products and regions contribute most to sales and margin? |
| Marketing analyst | Which customers have high monetary value or long recency? |
| Operations analyst | Where are returns or slow shipments concentrated? |
| Finance analyst | How do discounting, seasonality and product mix relate to profit? |

The synthetic generator deliberately injects missing values, duplicates, outliers and invalid dates. This makes the ETL process meaningful while avoiding real customer records. SQL views and business queries demonstrate joins, CTEs, window functions and reusable aggregations. Dashboards expose filters and export; model outputs demonstrate customer segmentation, profit estimation and sales forecasts.

The platform does not contain real inventory levels, production authentication, real-time ingestion or causal evidence of discount effectiveness. The profit target is derived from known order fields, so profit regression is an educational modelling exercise rather than proof of future profit prediction. Future work includes temporal backtesting, causal experiments, monitoring and reliable live database integration.
