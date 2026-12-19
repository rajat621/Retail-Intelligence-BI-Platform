# AI-Powered BI & Sales Analytics Platform
# Multi-purpose image: run the Streamlit dashboard by default, or override
# CMD to run the FastAPI backend / ETL pipeline / model training.

FROM python:3.11-slim

WORKDIR /app

# System dependencies for psycopg2 and matplotlib
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

EXPOSE 8501 8000

# Default: launch the Streamlit dashboard.
# Override for other services, e.g.:
#   docker run <image> uvicorn src.api.main:app --host 0.0.0.0 --port 8000
CMD ["streamlit", "run", "src/dashboard/app.py", "--server.address=0.0.0.0", "--server.port=8501"]
