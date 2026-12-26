# Zippto Night Owl Analytics — Project State

**Last updated:** 2026-12-26T22:22:00+05:30
**Current phase:** Phase 12 — Local Build Complete (awaiting user approval for public GitHub push / live deployment)
**Current task:** Final handoff & clean local Git commit

## Project Objective

Build a complete, reproducible, production-quality analytics project evaluating **Zippto's Night Owl Delivery Experiment** (midnight–04:00 IST delivery across 4 cities over 16 weeks, with an 8-week randomized free-delivery experiment). Answer the CFO's core concerns using actual data, rigorous statistical analysis, an interactive Streamlit dashboard, a one-page CFO memo PDF, and complete documentation ready for public GitHub submission.

## Completed Tasks

- [x] Phase 0: Project structure, Git init, isolated `.venv`, pinned `requirements.txt`, persistent tracking docs
- [x] Phase 1: Dataset download, extraction, forensic profiling (`data_dictionary.md`, `data_quality_report.md`)
- [x] Phase 2: Reproducible cleaning pipeline (`src/cleaning/pipeline.py`) + audit JSON + reconciliation tests
- [x] Phase 3: DuckDB star schema (`data/processed/zippto.duckdb`, 14 tables, 2 views, 896 store-nights costed)
- [x] Phase 4: Unit economics, break-even analysis, CFO scenario modeling (`unit_economics.py`, `cfo_scenarios.py`, `unit_economics.ipynb`)
- [x] Phase 5: All 12 business questions answered via reproducible DuckDB SQL (`reports/business_questions.md`, `.json`, `.sql`)
- [x] Phase 6: Randomized experiment analysis (SRM, balance, ITT, bootstrap CIs, user-clustered SEs, novelty decay, city heterogeneity)
- [x] Phase 7: Bonus analytics (cross-hour daytime behavior, 4-week Holt-Winters night demand forecast, safe predefined SQL explorer)
- [x] Phase 8: 7-page Streamlit + Plotly enterprise dashboard with custom CSS, global filters, turnaround simulator, and smoke tests
- [x] Phase 9: One-page executive CFO Memo PDF (`reports/cfo_memo.pdf`) visually inspected & verified (crisp `₹` glyphs, bold highlights, charts)
- [x] Phase 10: Honest AI judgment & verification report (`reports/ai_judgment.md`)
- [x] Phase 11: Automated QA (`pytest` 14/14 passing, 7/7 dashboard pages smoke-tested, 4/4 Jupyter notebooks executed)
- [x] Phase 12 (local): `README.md`, `docs/setup.md`, stray root duplicate files removed, ready for clean Git commit

## Pending / Requires User Authorization

- [ ] Public GitHub repository creation & push
- [ ] Live Streamlit Community Cloud deployment (and screenshot capture from live URL)
- [ ] Verify public submission links (GitHub URL, PDF URL, live dashboard URL)

## Latest Successful Validation

- `pytest -v`: **14 passed in 1.04s**
- `AppTest`: **7/7 dashboard pages rendered cleanly with zero exceptions**
- `scripts/build_notebooks.py`: **4/4 Jupyter notebooks executed cleanly**
- `reports/cfo_memo.pdf`: **1 page, 130 KB, visually verified with `read_file`**
- Reconciliation diff (store-night fixed vs allocated cost): **₹0.0000**

## Key Analytical Headline

- **Recommendation: MODIFY** (end ₹0 free delivery immediately + consolidate Gurugram & Hyderabad 4 → 2 night dark stores each).
- Swings 8-week night CM from **−₹6,31,513** to **+₹1,47,103** (**+₹58,148** at 85% retention; **+₹2,08,397 / 8 wks** at W16 steady-state run-rate).

## Next Exact Action

Request user approval to create/push the public GitHub repository and deploy `dashboard/app.py` to Streamlit Community Cloud.

## Commands Needed to Resume

```powershell
.venv\Scripts\pytest.exe -v
.venv\Scripts\streamlit.exe run dashboard/app.py
git status
```
