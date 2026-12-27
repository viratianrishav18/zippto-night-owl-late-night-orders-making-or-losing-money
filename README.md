# Zippto — Night Owl Delivery Experiment Analytics

A complete, reproducible, production-quality analytics platform evaluating **Zippto's Night Owl Delivery Experiment** (00:00–04:00 IST delivery across 4 Indian cities over 16 weeks, including an 8-week randomized free-delivery A/B test on 42,000 customers).

> **Executive Recommendation — MODIFY (Do Not Expand & Do Not Blanket-Discontinue)**  
> End the ₹0 free-delivery waiver immediately and consolidate **Gurugram & Hyderabad** from 4 → 2 night dark stores each. This swings 8-week night contribution margin from **−₹6,31,513** to **+₹1,47,103** (**+₹58,148** even at 85% demand retention; **+₹2,08,397 / 8 wks** at W16 steady-state run-rate).

---

## Key Findings at a Glance

| Metric / Finding | Result |
|---|---|
| Clean delivered orders (16 weeks) | **316,981** (from 340,249 raw rows) |
| Duplicate `order_id` rows removed | **3,702** (max IST timestamp diff = 0.0 s) |
| UTC-stamped raw rows normalized to IST | **102,224** (30.04%; `legacy_pos`) |
| Night order share (since launch, W9–W16) | **16.89%** (29,343 / 173,726) |
| Night vs Day AOV (GMV) | **₹475.08** vs **₹575.30** |
| Night vs Day On-Time % (SLA paradox) | **80.31%** (12.51m vs 15m SLA) vs **66.58%** (9.12m vs 10m SLA) |
| Night vs Day Refund Rate (GMV) | **2.72%** vs **1.81%** |
| Night vs Day Contribution Margin / Order | **−₹21.52** (refund-adj.: −₹24.36) vs **+₹97.17** |
| Most negative city CM / night order | **Hyderabad** (**−₹52.14**) · Gurugram −₹50.65 · Mumbai −₹9.41 · Bengaluru −₹1.77 |
| Night repeat rate (2+ night orders) | **85.72%** (7,687 / 8,968 night customers) |
| Experiment ITT lift (`free_delivery` vs `control`) | **+14.85%** (0.7467 vs 0.6501 orders/user; boot 95% CI [+10.2%, +19.9%], p = 1.66×10⁻¹⁰) |
| Novelty decay (W9 → W16) | **+36.57% in W9 → −0.03% in W16** (p = 0.994; slope −0.00337/wk, p < 0.0001) |
| Experiment variable CM / order impact | **−₹24.73/order** (₹37.26 vs ₹61.99, clustered SE ₹0.58) |

---

## Architecture & Tech Stack

- **Data Engineering:** Python 3.10, Pandas, PyArrow (Parquet), **DuckDB** (`data/processed/zippto.duckdb`)
- **Statistics & Forecasting:** SciPy, Statsmodels (cluster-robust OLS, Holt-Winters damped exponential smoothing), scikit-learn, 4,000-resample bootstrap CIs
- **Dashboard:** **Streamlit** + **Plotly** + custom enterprise CSS (7 interactive pages + global filters + interactive CFO turnaround simulator + safe read-only SQL explorer)
- **Reporting & QA:** ReportLab one-page CFO Memo PDF (`reports/cfo_memo.pdf`), 4 executed Jupyter notebooks, `pytest` (14 automated tests)

```text
├── data/                    # raw/ (gitignored), staging/, processed/ (zippto.duckdb + Parquet)
├── src/
│   ├── ingestion/           # Raw profiling & forensic quality inspection
│   ├── cleaning/            # Deterministic cleaning & audit pipeline
│   ├── transformations/     # DuckDB star-schema warehouse builder
│   ├── analytics/           # 12 business questions, unit economics, CFO scenarios, PDF memo
│   ├── experiments/         # SRM, balance, ITT, bootstrap CIs, novelty decay
│   └── forecasting/         # Cross-hour behavior & 4-week night demand forecast
├── sql/                     # Reusable mart definitions & all 12 business-question SQL queries
├── notebooks/               # 4 executed reproducible Jupyter notebooks
├── dashboard/               # Streamlit app (app.py, sections/, components/, styles/)
├── reports/                 # business_questions.md, experiment_readout.md, data_quality_report.md,
│                            # ai_judgment.md, cfo_memo.pdf, machine-readable JSON outputs
├── docs/                    # architecture.md, data_dictionary.md, data_quality_report.md,
│                            # methodology.md, setup.md
├── tests/                   # pytest suite (14 tests across cleaning, DQ, metrics, experiment)
└── PROJECT_STATE.md / TASKS.md / DECISIONS.md / HANDOFF.md / CHANGELOG.md
```

---

## Quick Start

```powershell
# 1. Create virtual environment & install pinned dependencies
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Extract dataset to data/raw/extracted/ and run full pipeline
python src/cleaning/pipeline.py
python src/transformations/build_duckdb.py
python src/analytics/unit_economics.py
python src/analytics/business_questions.py
python src/experiments/experiment_analysis.py
python src/analytics/cfo_scenarios.py
python src/forecasting/demand_forecast.py
python src/analytics/generate_cfo_memo.py

# 3. Run automated test suite
pytest -v

# 4. Launch interactive Streamlit dashboard
streamlit run dashboard/app.py
```

---

## Key Deliverables

- **CFO Memo (1-page PDF):** [reports/cfo_memo.pdf](reports/cfo_memo.pdf)
- **All 12 Business Questions & SQL:** [reports/business_questions.md](reports/business_questions.md) · [sql/business_questions/all_12_questions.sql](sql/business_questions/all_12_questions.sql)
- **Experiment Readout:** [reports/experiment_readout.md](reports/experiment_readout.md)
- **Data Quality Report:** [reports/data_quality_report.md](reports/data_quality_report.md)
- **AI Judgment & Verification:** [reports/ai_judgment.md](reports/ai_judgment.md)
- **Methodology & Data Dictionary:** [docs/methodology.md](docs/methodology.md) · [docs/data_dictionary.md](docs/data_dictionary.md)
- **Setup Guide:** [docs/setup.md](docs/setup.md)
- **Executed Notebooks:** [notebooks/](notebooks/) (`exploratory_analysis`, `data_quality`, `unit_economics`, `experiment_analysis`)
- **Interactive Dashboard:** `streamlit run dashboard/app.py` (7 pages)

## Deploy the Dashboard

The dashboard can be hosted on Streamlit Community Cloud and connected to this GitHub repository. Its entrypoint is `dashboard/app.py`; the deploy-specific dependencies are in `dashboard/requirements.txt`.

1. Open [share.streamlit.io](https://share.streamlit.io/) and sign in with GitHub.
2. Choose **Create app** → **Yup, I have an app**.
3. Set repository to `viratianrishav18/zippto-night-owl-late-night-orders-making-or-losing-money`, branch to `main`, and main file path to `dashboard/app.py`.
4. In **Advanced settings**, select Python 3.12, then deploy.

The repository includes the DuckDB file and three small Parquet files required by the dashboard. Raw CSVs and other generated data remain excluded from Git. Since the repository is public, dashboard data files in it are public too.

## Notes on Submission

- Raw dataset archives and intermediate generated data are excluded from Git via `.gitignore`; the four dashboard runtime files are included so the hosted app can start.
