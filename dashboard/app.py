"""Zippto Night Owl Analytics — Multi-page Streamlit Application."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.components.data_loader import FilterState, get_filter_options
from dashboard.sections import (
    customer_behavior,
    data_quality,
    executive_overview,
    experiment_analysis,
    forecasting_ask,
    night_vs_day,
    unit_economics,
)

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load design system CSS
css_path = Path(__file__).parent / "styles" / "theme.css"
st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

PAGES = {
    "Executive Overview": executive_overview.render,
    "Night vs Day Analysis": night_vs_day.render,
    "Unit Economics": unit_economics.render,
    "Experiment Analysis": experiment_analysis.render,
    "Customer Behavior": customer_behavior.render,
    "Data Quality": data_quality.render,
    "Forecasting & Ask Data": forecasting_ask.render,
}


def render_sidebar() -> tuple[str, FilterState]:
    opts = get_filter_options()
    min_d = opts["min_date"]
    max_d = opts["max_date"]
    if hasattr(min_d, "date"):
        min_d = min_d.date()
    if hasattr(max_d, "date"):
        max_d = max_d.date()

    with st.sidebar:
        st.markdown(
            '<div class="brand-box"><div class="brand-mark">🌙</div><div>'
            '<p class="brand-name">Zippto · Night Owl</p>'
            '<p class="brand-tag">Delivery Experiment & Unit Economics</p></div></div>',
            unsafe_allow_html=True,
        )

        page_name = st.radio("Navigation", list(PAGES.keys()), label_visibility="collapsed")

        st.markdown("---")
        st.caption("GLOBAL FILTERS")

        preset = st.selectbox(
            "Time Window",
            ["Post-Launch (W9–W16)", "Full 16 Weeks (W1–W16)", "Pre-Launch (W1–W8)", "Custom"],
            index=0,
        )
        if preset == "Post-Launch (W9–W16)":
            default_dates = (datetime.date(2026, 9, 28), max_d)
            default_weeks = (9, 16)
        elif preset == "Pre-Launch (W1–W8)":
            default_dates = (min_d, datetime.date(2026, 9, 27))
            default_weeks = (1, 8)
        else:
            default_dates = (min_d, max_d)
            default_weeks = (1, 16)

        if preset == "Custom":
            picked = st.date_input("Date Range", value=(datetime.date(2026, 9, 28), max_d), min_value=min_d, max_value=max_d)
            if isinstance(picked, (list, tuple)) and len(picked) == 2:
                d_start, d_end = picked[0], picked[1]
            else:
                d_start, d_end = min_d, max_d
            w_min, w_max = st.slider("Week Range", 1, 16, (1, 16))
        else:
            d_start, d_end = default_dates
            w_min, w_max = default_weeks

        cities = st.multiselect("City", options=opts["cities"], default=opts["cities"])
        hour_bands = st.multiselect("Hour Band (IST)", options=opts["hour_bands"], default=opts["hour_bands"])
        period = st.selectbox("Period", ["All", "Night", "Day"], index=0)
        exp_group = st.selectbox("Experiment Group", ["All", "free_delivery", "control"], index=0)

        st.markdown("---")
        st.caption("Cleaned `DELIVERED` orders · IST normalized · 896 store-nights costed")

    state = FilterState(
        cities=tuple(cities),
        date_start=str(d_start),
        date_end=str(d_end),
        week_min=int(w_min),
        week_max=int(w_max),
        hour_bands=tuple(hour_bands),
        period=period,
        exp_group=exp_group,
    )
    return page_name, state


def main() -> None:
    page_name, state = render_sidebar()
    PAGES[page_name](state)


if __name__ == "__main__":
    main()
