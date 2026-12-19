"""
Central configuration for the AI-Powered Business Intelligence & Sales Analytics Platform.

All paths, constants, and environment-driven settings live here so every
module (ETL, analytics, ML, dashboard, API) reads from a single source of truth.
"""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
REPORTS_DIR = ROOT_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
MODELS_DIR = ROOT_DIR / "src" / "models" / "artifacts"
SQL_DIR = ROOT_DIR / "database" / "sql"

for _dir in (RAW_DATA_DIR, PROCESSED_DATA_DIR, FIGURES_DIR, MODELS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Dataset generation parameters
# ---------------------------------------------------------------------------
N_ORDERS = int(os.getenv("N_ORDERS", 300_000))
N_CUSTOMERS = int(os.getenv("N_CUSTOMERS", 25_000))
N_PRODUCTS = int(os.getenv("N_PRODUCTS", 1_200))
N_SALES_REPS = int(os.getenv("N_SALES_REPS", 85))
N_SUPPLIERS = int(os.getenv("N_SUPPLIERS", 60))
N_WAREHOUSES = int(os.getenv("N_WAREHOUSES", 12))
RANDOM_SEED = int(os.getenv("RANDOM_SEED", 42))

DATE_START = "2021-01-01"
DATE_END = os.getenv("DATE_END") or __import__("datetime").date.today().isoformat()

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_DB = os.getenv("POSTGRES_DB", "bi_platform")
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}",
)

# ---------------------------------------------------------------------------
# AI Assistant
# ---------------------------------------------------------------------------
AI_PROVIDER = os.getenv("AI_PROVIDER", "openai")  # "openai" or "gemini"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_DIR = ROOT_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
