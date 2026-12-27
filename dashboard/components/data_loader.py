"""Shared data-loading, DuckDB caching, filter building, and UI helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORTS_DIR = ROOT / "reports"

PALETTE = {
    "night": "#1D4ED8",
    "night_light": "#60A5FA",
    "day": "#0F766E",
    "day_light": "#5EEAD4",
    "pos": "#059669",
    "neg": "#DC2626",
    "warn": "#D97706",
    "slate": "#334155",
    "muted": "#64748B",
    "grid": "#E2E8F0",
    "surface": "#FFFFFF",
}

CITY_COLORS = {
    "Bengaluru": "#1E3A8A",
    "Mumbai": "#0D9488",
    "Gurugram": "#D97706",
    "Hyderabad": "#DC2626",
}


@dataclass(frozen=True)
class FilterState:
    cities: tuple[str, ...]
    date_start: str
    date_end: str
    week_min: int
    week_max: int
    hour_bands: tuple[str, ...]
    period: str  # "All", "Night", "Day"
    exp_group: str  # "All", "free_delivery", "control"


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def query_df(sql: str) -> pd.DataFrame:
    """Cache read-only query results and cap memory across changing filter states."""
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


@st.cache_data(ttl=3600, max_entries=16, show_spinner=False)
def load_json_report(filename: str) -> dict[str, Any] | list[Any]:
    path = REPORTS_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(ttl=3600, max_entries=1, show_spinner=False)
def load_audit() -> dict[str, Any]:
    return json.loads((PROCESSED_DIR / "cleaning_audit.json").read_text(encoding="utf-8"))


@st.cache_data(ttl=3600, max_entries=8, show_spinner=False)
def load_parquet(filename: str) -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / filename)


@st.cache_data(ttl=3600, max_entries=1, show_spinner=False)
def get_filter_options() -> dict[str, Any]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cities = [r[0] for r in con.execute("SELECT DISTINCT city FROM fact_orders ORDER BY city").fetchall()]
        min_d, max_d = con.execute("SELECT MIN(order_date), MAX(order_date) FROM fact_orders").fetchone()
        hour_bands = [
            "00:00-03:59 (Night)",
            "04:00-05:59 (Early)",
            "06:00-11:59 (Morning)",
            "12:00-17:59 (Afternoon)",
            "18:00-21:59 (Evening)",
            "22:00-23:59 (Late Eve)",
        ]
        return {
            "cities": cities,
            "min_date": min_d,
            "max_date": max_d,
            "hour_bands": hour_bands,
        }
    finally:
        con.close()


def _sql_in(values: tuple[str, ...]) -> str:
    escaped = [v.replace("'", "''") for v in values]
    return ", ".join(f"'{v}'" for v in escaped)


def build_where_clause(f: FilterState, alias: str = "") -> str:
    p = f"{alias}." if alias else ""
    clauses = [
        f"{p}order_date BETWEEN DATE '{f.date_start}' AND DATE '{f.date_end}'",
        f"{p}week_num BETWEEN {int(f.week_min)} AND {int(f.week_max)}",
    ]
    if f.cities:
        clauses.append(f"{p}city IN ({_sql_in(f.cities)})")
    else:
        clauses.append("1=0")
    if f.hour_bands:
        clauses.append(f"{p}hour_band IN ({_sql_in(f.hour_bands)})")
    else:
        clauses.append("1=0")
    if f.period != "All":
        clauses.append(f"{p}period_label = '{f.period}'")
    if f.exp_group != "All":
        clauses.append(f"{p}experiment_group = '{f.exp_group}'")
    return " AND ".join(clauses)


def fmt_inr(val: float, compact: bool = False) -> str:
    if pd.isna(val):
        return "—"
    sign = "-" if val < 0 else ""
    a = abs(float(val))
    if compact:
        if a >= 1e7:
            return f"{sign}₹{a / 1e7:.2f} Cr"
        if a >= 1e5:
            return f"{sign}₹{a / 1e5:.2f} L"
        if a >= 1e3:
            return f"{sign}₹{a / 1e3:.1f}K"
    return f"{sign}₹{a:,.2f}" if a < 1000 else f"{sign}₹{a:,.0f}"


def kpi_card(label: str, value: str, delta: str = "", value_tone: str = "", delta_tone: str = "") -> None:
    v_cls = f"kpi-value {value_tone}".strip()
    d_cls = f"kpi-delta {delta_tone}".strip()
    delta_html = f'<div class="{d_cls}">{delta}</div>' if delta else ""
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">{label}</div><div class="{v_cls}">{value}</div>{delta_html}</div>',
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str, f: FilterState | None = None) -> None:
    pill = ""
    if f is not None:
        city_txt = "All 4 cities" if len(f.cities) == 4 else (f"{len(f.cities)} cities" if f.cities else "No city")
        pill = (
            f'<span class="filter-pill"><span class="filter-pill-dot"></span>{city_txt} · {f.date_start} → {f.date_end} · '
            f'W{f.week_min}–W{f.week_max} · {f.period} · {f.exp_group}</span>'
        )
    st.markdown(
        f'<div class="page-header"><div><p class="page-eyebrow"><span class="eyebrow-dot"></span>Zippto · Nightshift Control Room</p>'
        f'<h1 class="page-title">{title}</h1><p class="page-subtitle">{subtitle}</p></div>{pill}</div>',
        unsafe_allow_html=True,
    )


def style_plotly(fig: go.Figure, height: int = 340, legend_top: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        colorway=[PALETTE["night"], PALETTE["day"], PALETTE["night_light"], PALETTE["day_light"], PALETTE["warn"], PALETTE["pos"], PALETTE["neg"]],
        font=dict(family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", size=12, color="#334155"),
        margin=dict(l=40, r=20, t=42 if legend_top else 24, b=40),
        xaxis=dict(gridcolor="#F1F5F9", linecolor="#E2E8F0", zeroline=False),
        yaxis=dict(gridcolor="#F1F5F9", linecolor="#E2E8F0", zerolinecolor="#CBD5E1"),
        hoverlabel=dict(bgcolor="#172033", font_color="#FFFFFF", bordercolor="#172033"),
        transition=dict(duration=360, easing="cubic-in-out"),
    )
    if legend_top:
        fig.update_layout(
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, bgcolor="rgba(0,0,0,0)")
        )
    return fig
