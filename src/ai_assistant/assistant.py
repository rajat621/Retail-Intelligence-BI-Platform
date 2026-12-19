"""
AI Business Assistant.

Answers natural-language business questions ("Why did profit decrease?",
"Which products should we promote?") by first computing real analytics
results from the data (not letting the LLM guess numbers), then asking the
LLM to reason over and summarize those grounded results.

Supports OpenAI and Google Gemini; provider is selected via AI_PROVIDER in
.env. Requires OPENAI_API_KEY or GEMINI_API_KEY to be set.

Run standalone:
    python -m src.ai_assistant.assistant "Why did profit decrease last quarter?"
"""
from __future__ import annotations

import pandas as pd

from src.config import AI_PROVIDER, GEMINI_API_KEY, GEMINI_MODEL, OPENAI_API_KEY, OPENAI_MODEL
from src.logger import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a senior business intelligence analyst for a retail company.
You are given real, pre-computed analytics results (not raw data) — treat every number
in the CONTEXT as ground truth. Answer the user's question directly and concisely,
citing the specific numbers from the context. If the context doesn't contain enough
information to fully answer, say what additional analysis would be needed rather than
guessing. Keep answers to 3-6 sentences unless the question asks for a list.
End with one concrete, actionable recommendation when relevant."""


def _build_context(orders_df: pd.DataFrame) -> str:
    """Compute grounded analytics results relevant to common business questions.
    This reduces the risk of unsupported numerical claims but cannot guarantee factuality."""
    monthly = orders_df.groupby("year_month").agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum")
    ).reset_index().sort_values("year_month")

    last_two = monthly.tail(2)
    mom_change = None
    if len(last_two) == 2:
        prev, curr = last_two.iloc[0], last_two.iloc[1]
        mom_change = {
            "prev_month": prev["year_month"], "prev_profit": round(float(prev["profit"]), 2),
            "curr_month": curr["year_month"], "curr_profit": round(float(curr["profit"]), 2),
            "pct_change": round(100 * (curr["profit"] - prev["profit"]) / max(abs(prev["profit"]), 1), 2),
        }

    top_products = (
        orders_df.groupby("product_id")["profit"].sum().sort_values(ascending=False).head(5)
    )
    worst_products = (
        orders_df.groupby("product_id")["profit"].sum().sort_values().head(5)
    )

    category_col = "category" if "category" in orders_df.columns else None
    category_profit = (
        orders_df.groupby(category_col)["profit"].sum().sort_values(ascending=False).to_dict()
        if category_col else {}
    )

    region_col = "region" if "region" in orders_df.columns else None
    region_sales = (
        orders_df.groupby(region_col)["net_sales"].sum().sort_values(ascending=False).to_dict()
        if region_col else {}
    )

    total_profit = round(float(orders_df["profit"].sum()), 2)
    total_net_sales = round(float(orders_df["net_sales"].sum()), 2)
    avg_margin = round(float(orders_df["profit_margin_pct"].mean()), 2)

    context_lines = [
        f"Total net sales: ${total_net_sales:,.2f}",
        f"Total profit: ${total_profit:,.2f}",
        f"Average profit margin: {avg_margin}%",
        f"Month-over-month profit change (most recent 2 months): {mom_change}",
        f"Top 5 products by profit (product_id: total_profit): {top_products.round(2).to_dict()}",
        f"Bottom 5 products by profit (product_id: total_profit): {worst_products.round(2).to_dict()}",
        f"Profit by category: {({k: round(v, 2) for k, v in category_profit.items()})}",
        f"Net sales by region: {({k: round(v, 2) for k, v in region_sales.items()})}",
    ]
    return "\n".join(context_lines)


def _call_openai(question: str, context: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"CONTEXT:\n{context}\n\nQUESTION: {question}"},
        ],
        temperature=0.3,
        max_tokens=400,
    )
    return response.choices[0].message.content


def _call_gemini(question: str, context: str) -> str:
    import google.generativeai as genai

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(GEMINI_MODEL, system_instruction=SYSTEM_PROMPT)
    response = model.generate_content(f"CONTEXT:\n{context}\n\nQUESTION: {question}")
    return response.text


def answer_business_question(question: str, orders_df: pd.DataFrame, merged_df: pd.DataFrame | None = None) -> str:
    """Main entry point: computes grounded context, then queries the configured LLM provider."""
    df = merged_df if merged_df is not None else orders_df
    context = _build_context(df)

    if AI_PROVIDER == "gemini":
        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY not set in environment/.env")
        return _call_gemini(question, context)

    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment/.env")
    return _call_openai(question, context)


if __name__ == "__main__":
    import sys as _sys

    from src.config import PROCESSED_DATA_DIR

    question = " ".join(_sys.argv[1:]) or "Summarize last month's performance."
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv")
    products = pd.read_csv(PROCESSED_DATA_DIR / "products_clean.csv")
    merged = orders.merge(products[["product_id", "category"]], on="product_id")

    print(answer_business_question(question, orders_df=orders, merged_df=merged))
