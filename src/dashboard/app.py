"""
AI-Powered Business Intelligence & Sales Analytics Platform — Streamlit App.

Run:
    streamlit run src/dashboard/app.py

Pages:
    - Executive Overview   (KPIs, trend, category/region breakdown)
    - Sales & Profit        (deep dive, discount analysis)
    - Customers              (segmentation, LTV, churn risk)
    - Forecast                (30-day sales forecast)
    - AI Assistant            (natural-language Q&A over the analytics)
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running via `streamlit run src/dashboard/app.py` from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import io

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import PROCESSED_DATA_DIR, REPORTS_DIR

st.set_page_config(
    page_title="BI & Sales Analytics Platform",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Theming
# ---------------------------------------------------------------------------
CUSTOM_CSS = """
<style>
    .stMetric { background-color: rgba(46, 94, 170, 0.08); border-radius: 10px; padding: 12px; }
    section[data-testid="stSidebar"] { background-color: #0E1117; }
    .block-container { padding-top: 2rem; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Data loading (cached)
# ---------------------------------------------------------------------------
@st.cache_data
def load_data():
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv", parse_dates=["order_date"])
    products = pd.read_csv(PROCESSED_DATA_DIR / "products_clean.csv")
    customers = pd.read_csv(PROCESSED_DATA_DIR / "customers_clean.csv")

    merged = (
        orders
        .merge(products[["product_id", "product_name", "category", "sub_category"]], on="product_id")
        .merge(customers[["customer_id", "customer_type", "region", "country"]], on="customer_id")
    )
    return orders, products, customers, merged


@st.cache_data
def load_segments():
    path = PROCESSED_DATA_DIR / "customer_segments_kmeans.csv"
    if path.exists():
        return pd.read_csv(path)
    return None


@st.cache_data
def load_forecast():
    path = PROCESSED_DATA_DIR / "sales_forecast_next_30_days.csv"
    if path.exists():
        return pd.read_csv(path, parse_dates=["order_date"])
    return None


orders, products, customers, merged = load_data()

# ---------------------------------------------------------------------------
# Sidebar: navigation + global filters
# ---------------------------------------------------------------------------
st.sidebar.title("📊 BI Platform")
page = st.sidebar.radio(
    "Navigate",
    ["Executive Overview", "Sales & Profit", "Customers", "Forecast", "AI Assistant"],
)

st.sidebar.markdown("---")
st.sidebar.subheader("Filters")

date_min, date_max = merged["order_date"].min(), merged["order_date"].max()
date_range = st.sidebar.date_input("Order date range", value=(date_min, date_max), min_value=date_min, max_value=date_max)

regions = st.sidebar.multiselect("Region", sorted(merged["region"].unique()), default=[])
categories = st.sidebar.multiselect("Category", sorted(merged["category"].unique()), default=[])
customer_types = st.sidebar.multiselect("Customer Type", sorted(merged["customer_type"].dropna().unique()), default=[])

dark_mode = st.sidebar.toggle("Dark mode charts", value=True)
plotly_template = "plotly_dark" if dark_mode else "plotly_white"


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    filtered = df.copy()
    if isinstance(date_range, tuple) and len(date_range) == 2:
        filtered = filtered[(filtered["order_date"] >= pd.Timestamp(date_range[0])) &
                             (filtered["order_date"] <= pd.Timestamp(date_range[1]))]
    if regions:
        filtered = filtered[filtered["region"].isin(regions)]
    if categories:
        filtered = filtered[filtered["category"].isin(categories)]
    if customer_types:
        filtered = filtered[filtered["customer_type"].isin(customer_types)]
    return filtered


filtered = apply_filters(merged)

st.sidebar.markdown("---")
csv_buffer = io.StringIO()
filtered.to_csv(csv_buffer, index=False)
st.sidebar.download_button("⬇️ Export filtered data (CSV)", csv_buffer.getvalue(),
                            file_name="filtered_sales_data.csv", mime="text/csv")


# ---------------------------------------------------------------------------
# PAGE: Executive Overview
# ---------------------------------------------------------------------------
if page == "Executive Overview":
    st.title("Executive Overview")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Orders", f"{filtered['order_id'].nunique():,}")
    c2.metric("Net Sales", f"${filtered['net_sales'].sum():,.0f}")
    c3.metric("Total Profit", f"${filtered['profit'].sum():,.0f}")
    c4.metric("Avg Order Value", f"${filtered['net_sales'].mean():,.2f}")
    c5.metric("Avg Margin", f"{filtered['profit_margin_pct'].mean():.1f}%")

    st.markdown("### Monthly Net Sales & Profit Trend")
    monthly = filtered.groupby("year_month").agg(net_sales=("net_sales", "sum"), profit=("profit", "sum")).reset_index()
    monthly = monthly.sort_values("year_month")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=monthly["year_month"], y=monthly["net_sales"], name="Net Sales", mode="lines+markers"))
    fig.add_trace(go.Scatter(x=monthly["year_month"], y=monthly["profit"], name="Profit", mode="lines+markers", yaxis="y2"))
    fig.update_layout(
        template=plotly_template, height=420,
        yaxis=dict(title="Net Sales ($)"),
        yaxis2=dict(title="Profit ($)", overlaying="y", side="right"),
        legend=dict(orientation="h", y=1.1),
    )
    st.plotly_chart(fig, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Profit by Category")
        cat = filtered.groupby("category")["profit"].sum().sort_values(ascending=False).reset_index()
        fig = px.bar(cat, x="category", y="profit", template=plotly_template, color="profit", color_continuous_scale="Viridis")
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("### Net Sales by Region")
        reg = filtered.groupby("region")["net_sales"].sum().sort_values(ascending=False).reset_index()
        fig = px.pie(reg, names="region", values="net_sales", template=plotly_template, hole=0.4)
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# PAGE: Sales & Profit
# ---------------------------------------------------------------------------
elif page == "Sales & Profit":
    st.title("Sales & Profit Deep Dive")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Top 10 Products by Profit")
        top_products = filtered.groupby("product_name")["profit"].sum().sort_values(ascending=False).head(10).reset_index()
        fig = px.bar(top_products, x="profit", y="product_name", orientation="h", template=plotly_template)
        fig.update_yaxes(categoryorder="total ascending")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.markdown("### Bottom 10 Products by Margin")
        margin_by_product = filtered.groupby("product_name").agg(
            net_sales=("net_sales", "sum"), profit=("profit", "sum")
        ).reset_index()
        margin_by_product["margin_pct"] = (margin_by_product["profit"] / margin_by_product["net_sales"].replace(0, pd.NA) * 100)
        worst = margin_by_product.dropna().sort_values("margin_pct").head(10)
        fig = px.bar(worst, x="margin_pct", y="product_name", orientation="h", template=plotly_template, color_discrete_sequence=["#D65F5F"])
        fig.update_yaxes(categoryorder="total descending")
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("### Discount vs. Profit Relationship")
    sample = filtered.sample(min(4000, len(filtered)), random_state=42) if len(filtered) else filtered
    fig = px.scatter(sample, x="discount", y="profit", color="category", template=plotly_template, opacity=0.5)
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("### Seasonality")
    col3, col4 = st.columns(2)
    with col3:
        month_sales = filtered.groupby("order_month")["net_sales"].mean().reset_index()
        fig = px.bar(month_sales, x="order_month", y="net_sales", template=plotly_template, title="Avg Sales by Month")
        st.plotly_chart(fig, use_container_width=True)
    with col4:
        dow_sales = filtered.groupby("order_day_of_week")["net_sales"].sum().reset_index()
        fig = px.bar(dow_sales, x="order_day_of_week", y="net_sales", template=plotly_template, title="Total Sales by Day of Week")
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# PAGE: Customers
# ---------------------------------------------------------------------------
elif page == "Customers":
    st.title("Customer Analytics")

    segments = load_segments()

    col1, col2, col3 = st.columns(3)
    col1.metric("Unique Customers", f"{filtered['customer_id'].nunique():,}")
    col2.metric("Avg Lifetime Value", f"${filtered.groupby('customer_id')['net_sales'].sum().mean():,.2f}")
    col3.metric("Repeat Purchase Rate",
                f"{(filtered.groupby('customer_id')['order_id'].nunique() > 1).mean() * 100:.1f}%")

    st.markdown("### Top 15 Customers by Lifetime Value")
    top_customers = filtered.groupby("customer_id").agg(net_sales=("net_sales", "sum")).sort_values(
        "net_sales", ascending=False).head(15).reset_index()
    fig = px.bar(top_customers, x="customer_id", y="net_sales", template=plotly_template)
    fig.update_xaxes(type="category")
    st.plotly_chart(fig, use_container_width=True)

    if segments is not None:
        st.markdown("### Customer Segmentation (K-Means)")
        col4, col5 = st.columns([1, 2])
        with col4:
            seg_counts = segments["segment_label"].value_counts().reset_index()
            seg_counts.columns = ["segment", "customers"]
            fig = px.pie(seg_counts, names="segment", values="customers", template=plotly_template, hole=0.4)
            st.plotly_chart(fig, use_container_width=True)
        with col5:
            fig = px.scatter(
                segments.sample(min(3000, len(segments)), random_state=42),
                x="frequency", y="monetary", color="segment_label", template=plotly_template,
                labels={"frequency": "Order Frequency", "monetary": "Lifetime Value ($)"},
            )
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Run `python -m src.models.customer_segmentation` to populate segment data.")


# ---------------------------------------------------------------------------
# PAGE: Forecast
# ---------------------------------------------------------------------------
elif page == "Forecast":
    st.title("Sales Forecast")

    forecast = load_forecast()
    if forecast is not None:
        historical = orders.groupby("order_date")["net_sales"].sum().reset_index().tail(90)

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=historical["order_date"], y=historical["net_sales"], name="Historical (last 90 days)", mode="lines"))
        fig.add_trace(go.Scatter(x=forecast["order_date"], y=forecast["net_sales"], name="Forecast (next 30 days)", mode="lines+markers", line=dict(dash="dash")))
        fig.update_layout(template=plotly_template, height=450, title="Historical vs. Forecasted Net Sales")
        st.plotly_chart(fig, use_container_width=True)

        c1, c2 = st.columns(2)
        c1.metric("Forecasted 30-Day Total", f"${forecast['net_sales'].sum():,.0f}")
        c2.metric("Forecasted Avg Daily Sales", f"${forecast['net_sales'].mean():,.0f}")

        st.markdown("### Forecast Detail")
        st.dataframe(forecast.style.format({"net_sales": "${:,.2f}"}), use_container_width=True)
    else:
        st.info("Run `python -m src.forecast.sales_forecast` to generate forecast data.")


# ---------------------------------------------------------------------------
# PAGE: AI Assistant
# ---------------------------------------------------------------------------
elif page == "AI Assistant":
    st.title("AI Business Assistant")
    st.caption("Ask questions about your sales data in plain English. Powered by the analytics results in this platform.")

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input("e.g. Why did profit decrease last quarter?")
    if prompt:
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Analyzing..."):
                try:
                    from src.ai_assistant.assistant import answer_business_question
                    response = answer_business_question(prompt, orders_df=orders, merged_df=merged)
                except Exception as e:
                    response = (
                        f"I couldn't reach the AI provider ({e}). Set OPENAI_API_KEY or GEMINI_API_KEY "
                        "in your .env file to enable this feature."
                    )
                st.markdown(response)
        st.session_state.chat_history.append({"role": "assistant", "content": response})
