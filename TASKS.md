# Project Checklist — Zippto Night Owl Analytics

Status legend:
- `[ ]` Not started
- `[/]` In progress
- `[x]` Completed and verified
- `[!]` Blocked

---

## Phase 0 — Project Initialization
- [x] Inspect current working directory
- [x] Check whether an existing project exists
- [x] Create project directory structure
- [x] Initialize Git repository
- [x] Create `PROJECT_STATE.md`, `TASKS.md`, `DECISIONS.md`, `HANDOFF.md`, `CHANGELOG.md`
- [x] Create technical architecture document (`docs/architecture.md`)
- [x] Create `.gitignore`
- [x] Establish isolated Python environment (`.venv`) and pin dependencies (`requirements.txt`)

## Phase 1 — Dataset Investigation
- [x] Download `zippto_night_owl_v1.1.zip`
- [x] Extract ZIP preserving raw archive (`data/raw/extracted/`)
- [x] Read `questions.md` and `README.md`
- [x] Inventory every dataset file (format, size, row count, columns)
- [x] Identify primary/foreign keys and entity relationships
- [x] Inspect cost sheets (`cost_sheet.json`, `cost_rider_by_hour.csv`)
- [x] Identify missing values
- [x] Investigate duplicate records (`3,702` duplicate IDs; `1,133` exact; 0.0s IST diff)
- [x] Investigate city spelling inconsistencies (13 variants → 4 cities)
- [x] Investigate mixed UTC and IST timestamps (`102,224` UTC rows)
- [x] Investigate refund representation (`-R` rows, exact +6.0h offset)
- [x] Identify test orders (`917` raw rows, `900` unique IDs, `C_TEST_QA`, GMV ₹1)
- [x] Identify experiment assignment consistency (`42,000` users, 100% fee compliance)
- [x] Write `docs/data_dictionary.md`
- [x] Write `docs/data_quality_report.md` & `reports/data_quality_report.md`

## Phase 2 — Data Cleaning & Engineering
- [x] Build cleaning pipeline (`src/cleaning/pipeline.py`) preserving raw files
- [x] Normalize city names with explicit audited mapping
- [x] Detect and normalize mixed UTC/IST timestamps to IST (preserving raw columns)
- [x] Deduplicate order records with deterministic rules & audit trail
- [x] Reconcile refunds without treating refund rows as new orders
- [x] Exclude test orders (`is_test`, `C_TEST_QA`)
- [x] Identify cancelled orders and create cleaned delivered-orders dataset (`316,981` rows)
- [x] Generate reconciliation metrics (`data/processed/cleaning_audit.json`)
- [x] Add automated validation tests (`tests/test_cleaning.py`, `tests/test_data_quality.py`)

## Phase 3 — Analytical Data Model (DuckDB)
- [x] Build star-schema DuckDB database (`data/processed/zippto.duckdb`)
- [x] Build analytical mart tables & views (`dim_calendar`, `fact_store_operating_costs`, `fact_order_costs`, `fact_orders`, etc.)
- [x] Ensure night store operating costs include zero-order store-nights via `CROSS JOIN` (896 store-nights = ₹20,60,800)
- [x] Document methodology (`docs/methodology.md`)

## Phase 4 — Unit Economics
- [x] Verify GMV, discounts, refunds, net revenue definitions from `cost_sheet.json`
- [x] Allocate rider, packaging, and night store costs accurately (diff ₹0.0000)
- [x] Compute contribution margin by hour, night/day, city, store-night
- [x] Compute CFO turnaround scenarios (`src/analytics/cfo_scenarios.py`)
- [x] Execute `notebooks/unit_economics.ipynb`

## Phase 5 — Answer All 12 Business Questions
- [x] Build reproducible SQL/Python query runner (`src/analytics/business_questions.py`)
- [x] Answer and verify Q1–Q12 with exact definitions & SQL (`sql/business_questions/all_12_questions.sql`)
- [x] Export `reports/business_questions.json` and `reports/business_questions.md`

## Phase 6 — Experiment Analysis
- [x] Randomization & balance checks (SRM p=0.339, city p=0.493, pre-launch covariates, fee compliance)
- [x] Primary ITT outcome: `+14.85%` (boot 95% CI `[+10.2%, +19.9%]`, p=`1.66e-10`)
- [x] Secondary outcomes (conversion, repeat, day orders, AOV, net rev, var CM, full CM)
- [x] Order-level user-clustered SE tests (`AOV`, `var_cm/order`, `full_cm/order`)
- [x] Novelty effect analysis across W9–W16 (`+36.6%` → `-0.03%`, p=`0.994`)
- [x] Save `reports/experiment_results.json`, `reports/experiment_readout.md`, and executed `notebooks/experiment_analysis.ipynb`

## Phase 7 — Bonus Analytics
- [x] Daytime behavior of night users vs non-night users (zero cannibalization/halo)
- [x] 4-week night demand forecast with W15–W16 time-based validation (Holt-Winters RMSE 20.27, MAPE 3.12%)
- [x] Safe predefined-query "Ask the Data" interface

## Phase 8 — Professional Interactive Dashboard (Streamlit)
- [x] Design system & custom CSS (`dashboard/styles/theme.css`)
- [x] Caching & filter helper layer (`dashboard/components/data_loader.py`)
- [x] All 7 pages built & smoke-tested via `AppTest` (Executive Overview, Night vs Day, Unit Economics + Turnaround Simulator, Experiment Analysis, Customer Behavior, Data Quality, Forecasting & Ask Data)
- [x] Fix PyArrow mixed-type warning on Data Quality page

## Phase 9 — CFO Memo
- [x] Draft concise, evidence-driven 1-page CFO memo (`src/analytics/generate_cfo_memo.py`)
- [x] Export formatted PDF (`reports/cfo_memo.pdf`) with Unicode DejaVu Sans (`₹` + bold family)
- [x] Visually verify rendered PDF page image via `read_file`

## Phase 10 — AI Judgment
- [x] Write honest `reports/ai_judgment.md` with real mistakes caught & verified

## Phase 11 — Testing & Quality Assurance
- [x] `pytest -v`: 14/14 passing
- [x] All 4 Jupyter notebooks executed without errors
- [x] All 7 dashboard pages verified error-free via `AppTest`
- [x] Remove accidental stray raw dataset copies from repo root

## Phase 12 — Documentation & Submission
- [x] Write comprehensive `README.md` and `docs/setup.md`
- [x] Update all project-state files
- [ ] Clean local Git commit (next command)
- [ ] Publish to public GitHub repository (requires user approval)
- [ ] Deploy live Streamlit dashboard & verify public URLs (requires user approval)
