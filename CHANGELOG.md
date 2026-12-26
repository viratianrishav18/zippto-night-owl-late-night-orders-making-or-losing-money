# Changelog

All notable changes to the Zippto Night Owl Analytics project are documented in this file.

## [1.0.0] — 2026-12-26
### Added
- Forensic profiling (`src/ingestion/profile_raw.py`, `deep_inspect.py`) and full documentation (`docs/data_dictionary.md`, `docs/data_quality_report.md`, `docs/methodology.md`, `docs/setup.md`).
- Deterministic cleaning pipeline (`src/cleaning/pipeline.py`) reconciling `340,249` raw → `316,981` clean delivered orders with full audit JSON.
- DuckDB analytical star schema (`src/transformations/build_duckdb.py`) with 896-row `CROSS JOIN` store-night cost allocation table.
- All 12 business questions runner (`src/analytics/business_questions.py`), SQL file, JSON, and Markdown report.
- Unit economics & CFO turnaround scenario model (`src/analytics/unit_economics.py`, `src/analytics/cfo_scenarios.py`).
- Randomized experiment analysis (`src/experiments/experiment_analysis.py`) with SRM, balance checks, bootstrap 95% CIs, user-clustered SEs, and novelty decay test.
- Bonus analytics: daytime behavior comparison & 4-week Holt-Winters night demand forecast (`src/forecasting/demand_forecast.py`).
- 7-page Streamlit + Plotly enterprise dashboard (`dashboard/`) with custom CSS, global filters, turnaround simulator, and safe read-only SQL explorer.
- 1-page ReportLab CFO Memo PDF (`reports/cfo_memo.pdf`) with embedded Matplotlib charts and Unicode DejaVu Sans (`₹` + bold family).
- Honest AI Judgment report (`reports/ai_judgment.md`).
- 4 executed reproducible Jupyter notebooks (`notebooks/`).
- 14 automated `pytest` tests across cleaning, data quality, metrics, and experiment integrity.

### Fixed
- Dropped duplicate raw `city` column prior to renaming `city_clean` → `city` in `src/cleaning/pipeline.py`.
- Registered DejaVu Sans font family in `src/analytics/generate_cfo_memo.py` to fix missing `₹` glyphs and inline bold rendering; expanded right-chart y-limit to avoid legend overlap.
- Cast mixed-type `Value` column to `str` in `dashboard/pages/data_quality.py` to eliminate PyArrow serialization warning.
- Removed 9 accidental duplicate raw dataset files from repository root after verifying byte-for-byte match with `data/raw/extracted/`.
- Replaced dataset README in repo root with comprehensive project `README.md`.

## [0.1.0] — 2026-12-26
### Added
- Initial project directory structure, `.gitignore`, `docs/architecture.md`, and persistent project-state files.
