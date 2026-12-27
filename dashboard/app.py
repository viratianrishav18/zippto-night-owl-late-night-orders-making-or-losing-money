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
    page_title="Zippto Night Owl Studio",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load design system CSS
css_path = Path(__file__).parent / "styles" / "theme.css"
st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

PAGES = {
    "📊 Executive Brief": executive_overview.render,
    "🌗 Night vs Day": night_vs_day.render,
    "💠 Unit Economics": unit_economics.render,
    "🧪 Experiment Lab": experiment_analysis.render,
    "👥 Customer Lens": customer_behavior.render,
    "🛡️ Data Quality": data_quality.render,
    "🔭 Forecast & Ask": forecasting_ask.render,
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
            '<div class="brand-box"><div class="brand-mark" aria-hidden="true">'
            '<svg class="brand-logo" viewBox="0 0 48 48" focusable="false">'
            '<defs><linearGradient id="brand-planet" x1="8" y1="8" x2="40" y2="40" gradientUnits="userSpaceOnUse">'
            '<stop stop-color="#67E8F9"/><stop offset="0.52" stop-color="#818CF8"/><stop offset="1" stop-color="#F472B6"/>'
            '</linearGradient><radialGradient id="brand-halo"><stop stop-color="#A78BFA" stop-opacity="0.42"/>'
            '<stop offset="1" stop-color="#60A5FA" stop-opacity="0"/></radialGradient></defs>'
            '<circle class="logo-halo" cx="24" cy="24" r="22" fill="url(#brand-halo)"/>'
            '<ellipse class="logo-orbit orbit-a" cx="24" cy="24" rx="20" ry="9" transform="rotate(-28 24 24)"/>'
            '<ellipse class="logo-orbit orbit-b" cx="24" cy="24" rx="15" ry="20" transform="rotate(34 24 24)"/>'
            '<g class="logo-satellite-path"><circle class="logo-satellite" cx="43" cy="24" r="2.8"/></g>'
            '<circle class="logo-planet" cx="24" cy="24" r="9.2" fill="url(#brand-planet)"/>'
            '<circle class="logo-crescent" cx="28.4" cy="19.7" r="7.3"/>'
            '<path class="logo-sparkle" d="M9 10.6l1 2.2 2.2 1-2.2 1-1 2.2-1-2.2-2.2-1 2.2-1z"/>'
            '</svg></div><div>'
            '<p class="brand-name">Zippto <span>Night Owl Studio</span></p>'
            '<p class="brand-tag">Delivery intelligence · 4 cities</p></div></div>',
            unsafe_allow_html=True,
        )

        st.markdown('<div class="sidebar-kicker">Workspace</div>', unsafe_allow_html=True)
        page_name = st.radio("Navigation", list(PAGES.keys()), label_visibility="collapsed", key="workspace_navigation")

        st.markdown("---")
        st.markdown(
            '<div class="filter-panel-heading"><span>Global filters</span><span class="live-indicator">LIVE</span></div>',
            unsafe_allow_html=True,
        )

        if st.button("↺  Reset filters", key="reset_global_filters", type="secondary", width="stretch"):
            st.session_state["time_window_filter"] = "Post-Launch (W9–W16)"
            st.session_state["city_filter"] = opts["cities"]
            st.session_state["hour_filter"] = opts["hour_bands"]
            st.session_state["period_filter"] = "All"
            st.session_state["experiment_filter"] = "All"
            st.session_state["custom_date_range"] = (datetime.date(2026, 9, 28), max_d)
            st.session_state["week_range"] = (1, 16)
            st.rerun()

        preset = st.selectbox(
            "Time Window",
            ["Post-Launch (W9–W16)", "Full 16 Weeks (W1–W16)", "Pre-Launch (W1–W8)", "Custom"],
            index=0,
            key="time_window_filter",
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
            picked = st.date_input(
                "Date Range",
                value=(datetime.date(2026, 9, 28), max_d),
                min_value=min_d,
                max_value=max_d,
                key="custom_date_range",
            )
            if isinstance(picked, (list, tuple)) and len(picked) == 2:
                d_start, d_end = picked[0], picked[1]
            else:
                d_start, d_end = min_d, max_d
            w_min, w_max = st.slider("Week Range", 1, 16, (1, 16), key="week_range")
        else:
            d_start, d_end = default_dates
            w_min, w_max = default_weeks

        cities = st.multiselect("City", options=opts["cities"], default=opts["cities"], key="city_filter")
        hour_bands = st.multiselect("Hour Band (IST)", options=opts["hour_bands"], default=opts["hour_bands"], key="hour_filter")
        period = st.radio("Period", ["All", "Night", "Day"], index=0, horizontal=True, key="period_filter")
        exp_choice = st.radio(
            "Experiment group",
            ["All", "Free delivery", "Control"],
            index=0,
            horizontal=True,
            key="experiment_filter",
        )
        exp_group = {"Free delivery": "free_delivery", "Control": "control"}.get(exp_choice, "All")

        st.markdown("---")
        st.caption("Clean delivered orders · IST normalized · 896 store-nights costed")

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
