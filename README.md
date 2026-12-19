# Retail Intelligence | Sales Analytics & Machine Learning

**[Download the complete project source](retail-intelligence-source.zip)** — includes the original folder structure, Python modules, SQL scripts, notebook, Docker configuration and tests. Extract the archive before following the local setup below.

An end-to-end retail analytics project combining a reproducible Python ETL pipeline,
PostgreSQL reporting, exploratory data analysis, statistics, interactive business
dashboards, customer segmentation, sales forecasting and profit modelling.

Built on a **synthetic retail dataset** (300,000 order line items by default),
with intentional missing values, duplicates, invalid dates and outliers.
No real customer data or trained model files are distributed.

## What the platform does

| Area | Implementation |
| --- | --- |
| Data engineering | Faker-generated relational CSVs; Pandas cleaning, financial validation and feature engineering |
| SQL analysis | PostgreSQL schema, views, PL/pgSQL functions and business queries covering sales, margins, customers, regions and returns |
| Analytics | EDA, hypothesis tests, ANOVA, correlation and regression |
| Machine learning | RFM/K-Means customer segmentation, XGBoost sales forecasting and profit regression, SHAP explanations |
| Business intelligence | Streamlit dashboards with drill-down filters, Plotly charts, and CSV export |
| API | FastAPI endpoints for KPIs, product rankings, regions, monthly sales and model outputs |
| Applied AI | Optional LLM assistant based on computed aggregates |
| Quality | Offline tests, environment-based configuration, Docker setup |

## Architecture

```mermaid
flowchart LR
    A[Synthetic retail tables] --> B[ETL and validation]
    B --> C[Clean CSV data]
    C --> D[(PostgreSQL)]
    D --> E[SQL analytics]
    C --> F[EDA and statistics]
    C --> G[ML and forecast]
    C --> H[Streamlit dashboard]
    C --> I[FastAPI]
    G --> H
    G --> I
    H --> J[Optional AI assistant]
    I --> J
```

The dashboards and API read cleaned CSVs and precomputed model outputs;
PostgreSQL is a separate reporting path. See the architecture and data dictionary
in `docs/`.

## Run locally

Python 3.11+ is required. Install the dependencies and generate the synthetic data:

```bash
python -m venv .venv
# Activate your virtual environment, then:
python -m pip install -r requirements.txt
python -m src.etl.generate_dataset
python -m src.etl.clean_data
streamlit run src/dashboard/app.py
```

The dashboard runs at http://localhost:8501. In another terminal, run
`uvicorn src.api.main:app --reload` for the API and open http://localhost:8000/docs.

For the full pipeline, including EDA, statistical tests and model training,
run `bash run_pipeline.sh --skip-db` from the project root. The default full
dataset and hyperparameter searches can take time. Set `N_ORDERS`,
`N_CUSTOMERS`, and `DATE_END` in your environment to configure the generator.

### SQL reporting

Use a dedicated, disposable PostgreSQL database named `bi_platform`.
The schema script drops existing tables and the loader refreshes the dataset,
so **never point these commands at an existing production database**.

```bash
psql -d bi_platform -f database/sql/01_schema.sql
psql -d bi_platform -f database/sql/02_views.sql
psql -d bi_platform -f database/sql/03_procedures_functions.sql
python -m src.etl.load_to_postgres
```

Explore `database/sql/04_business_queries.sql` for detailed queries. Copy
`.env.example` to `.env` only when customizing local settings or configuring an
optional AI provider. Leave provider keys blank for ordinary analytics.

### Docker

For a disposable local database and dashboard:

```bash
docker compose up -d postgres
docker compose --profile setup run --rm prepare
docker compose up dashboard api
```

The setup job generates and loads sample data. Training the optional ML outputs
is a separate step using the Python pipeline.

## Verification

```bash
python -m unittest discover -s tests -p 'test_quality.py' -v
python -m unittest discover -s tests -p 'test_api.py' -v
```

During preparation for publication, **6 data-quality and 9 API tests passed**
using temporary, synthetic fixtures. The tests cover invalid discounts, duplicate
order IDs, financial identities, time features, correct KPI totals, ordering,
validation and safe handling of an unavailable AI provider. The original pytest
cleaning tests are also included for use with `pytest tests/ -v`.

Full database, model-training and Docker integration were not rerun in this
publication pass. Generated charts, CSVs and model artifacts can be recreated
using the included scripts.

## Limitations

- All data and KPI outputs are simulated; they do not represent commercial outcomes.
- Profit is derived from known order inputs, so the regression is primarily a modelling demonstration.
- The forecast's one-step holdout validation does not measure the full recursive 30-day forecast error.
- RFM segments are descriptive behavioral groups, not validated churn predictions.
- The assistant is grounded in computed aggregates, but model output still requires verification.
- The application is a local prototype with no production authentication or authorization.

MIT License.
