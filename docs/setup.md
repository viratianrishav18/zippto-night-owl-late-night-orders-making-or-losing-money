# Setup & Reproduction Guide

## Prerequisites
- Python 3.10+
- `pip` (or `uv`)
- Git

## Installation

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Dataset Placement

Download `zippto_night_owl_v1.1.zip` from the official assignment source into `data/raw/` and extract into `data/raw/extracted/` so the following files exist:
- `data/raw/extracted/orders.csv`
- `data/raw/extracted/customers.csv`
- `data/raw/extracted/stores.csv`
- `data/raw/extracted/riders.csv`
- `data/raw/extracted/experiment_assignment.csv`
- `data/raw/extracted/cost_rider_by_hour.csv`
- `data/raw/extracted/cost_sheet.json`
- `data/raw/extracted/questions.md`

## Full Pipeline Execution

```powershell
python src/cleaning/pipeline.py
python src/transformations/build_duckdb.py
python src/analytics/unit_economics.py
python src/analytics/business_questions.py
python src/experiments/experiment_analysis.py
python src/analytics/cfo_scenarios.py
python src/forecasting/demand_forecast.py
python src/analytics/generate_cfo_memo.py
```

## Verification & Dashboard

```powershell
# Automated tests (14 checks)
pytest -v

# Execute Jupyter notebooks
python scripts/build_notebooks.py

# Launch Streamlit dashboard
streamlit run dashboard/app.py
```
