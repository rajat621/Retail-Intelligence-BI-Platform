# Architecture

The platform has two independent consumption paths: SQL reporting in PostgreSQL and Python-based analytics on cleaned CSVs.

```mermaid
flowchart TD
    A[Synthetic retail generator] --> B[Raw CSV tables]
    B --> C[Cleaning and validation]
    C --> D[Processed CSV tables]
    D --> E[(PostgreSQL)]
    E --> F[SQL queries and views]
    D --> G[EDA and statistics]
    D --> H[RFM clustering and regression]
    D --> I[Time-series forecasting]
    D --> J[Streamlit dashboard]
    D --> K[FastAPI]
    H --> J
    I --> J
    H --> K
    I --> K
    J --> L[Optional LLM assistant]
    K --> L
```

## Data grain and relationships

The generator produces one retail order line per original order ID. Products, customers,
sales reps, warehouses, suppliers and regions provide dimensions. Returns and shipping
hold related facts. The cleaning stage removes duplicate IDs and invalid rows, repairs
missing values and invalid discounts, caps selected raw inputs, recomputes financial
totals and produces calendar features. Returns and shipping are filtered to surviving
order IDs. See [DATA_DICTIONARY.md](DATA_DICTIONARY.md) for the schema.

## Design trade-offs

- Pandas makes batch processing straightforward and locally reproducible; larger datasets would need partitioning or a query engine.
- SQL views support reusable PostgreSQL analytics; the current dashboard and API use CSV caches rather than querying the live database.
- Time-based holdout and lagged features reduce forecasting leakage. Recursive forecasting has a different error profile from one-step evaluation.
- K-Means segments are behavioral groupings, not proven churn labels.
- Computed aggregates are passed to the optional LLM rather than sending individual customer records. The model can still produce unsupported conclusions.
- This is a local portfolio prototype, not a production multi-user deployment.
