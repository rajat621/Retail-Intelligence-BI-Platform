#!/usr/bin/env bash
# =============================================================================
# run_pipeline.sh — orchestrates the full platform end-to-end.
#
# Usage:
#   ./run_pipeline.sh              # full pipeline (data -> DB -> analytics -> ML)
#   ./run_pipeline.sh --skip-db    # skip PostgreSQL steps (data + analytics + ML only)
# =============================================================================
set -euo pipefail

SKIP_DB=false
if [[ "${1:-}" == "--skip-db" ]]; then
    SKIP_DB=true
fi

echo "=============================================="
echo " AI-Powered BI & Sales Analytics Platform"
echo " Full pipeline run"
echo "=============================================="

echo -e "\n[1/8] Generating synthetic dataset..."
python -m src.etl.generate_dataset

echo -e "\n[2/8] Cleaning & feature-engineering data..."
python -m src.etl.clean_data

if [[ "$SKIP_DB" == "false" ]]; then
    echo -e "\n[3/8] Applying PostgreSQL schema..."
    psql -d "${POSTGRES_DB:-bi_platform}" -f database/sql/01_schema.sql
    psql -d "${POSTGRES_DB:-bi_platform}" -f database/sql/02_views.sql
    psql -d "${POSTGRES_DB:-bi_platform}" -f database/sql/03_procedures_functions.sql

    echo -e "\n[4/8] Loading data into PostgreSQL..."
    python -m src.etl.load_to_postgres
else
    echo -e "\n[3/8] Skipping PostgreSQL schema (--skip-db)"
    echo "[4/8] Skipping PostgreSQL load (--skip-db)"
fi

echo -e "\n[5/8] Running EDA & generating visualizations..."
python -m src.analytics.eda

echo -e "\n[6/8] Running statistical analysis..."
python -m src.analytics.statistics_analysis

echo -e "\n[7/8] Training ML models (segmentation, forecast, profit prediction)..."
python -m src.models.customer_segmentation
python -m src.forecast.sales_forecast
python -m src.models.profit_prediction

echo -e "\n[8/8] Running test suite..."
pytest tests/ -v

echo -e "\n=============================================="
echo " Pipeline complete."
echo " Launch the dashboard:  streamlit run src/dashboard/app.py"
echo " Launch the API:        uvicorn src.api.main:app --reload"
echo "=============================================="
