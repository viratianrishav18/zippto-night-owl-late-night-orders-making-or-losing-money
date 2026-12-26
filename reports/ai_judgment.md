# AI Judgment & Verification Report

**Project:** Zippto — Night Owl Delivery Experiment Analytics

## 1. Where AI Assisted

AI coding and analytical assistance was used end-to-end across:
- Initial forensic data profiling (`src/ingestion/profile_raw.py`, `src/ingestion/deep_inspect.py`)
- Designing and implementing the deterministic cleaning pipeline (`src/cleaning/pipeline.py`) and DuckDB star schema (`src/transformations/build_duckdb.py`)
- Authoring analytical SQL for the 12 official business questions (`src/analytics/business_questions.py`)
- Writing statistical experiment code (`src/experiments/experiment_analysis.py`), unit-economics scenarios (`src/analytics/cfo_scenarios.py`), and demand forecasting (`src/forecasting/demand_forecast.py`)
- Designing and building the multi-page Streamlit + Plotly dashboard (`dashboard/`) and ReportLab CFO memo (`src/analytics/generate_cfo_memo.py`)
- Authoring documentation, project-state tracking files, and automated `pytest` verification tests

## 2. How Generated Code & Calculations Were Independently Validated

Every key analytical output was cross-checked rather than trusted on first generation:
1. **Exact reconciliation invariants (`tests/test_cleaning.py`):** Confirmed `340,249` raw rows minus `3,702` duplicate IDs minus `900` test orders minus `10,005` linked `-R` refund rows minus `8,661` cancelled orders equals **exactly `316,981`** clean delivered orders — with zero rounding gaps.
2. **Duplicate forensic verification:** Rather than naively calling `df.drop_duplicates()`, the script checked whether duplicate `order_id`s conflicted in timestamp (after UTC→IST conversion), GMV, or status. It verified max timestamp diff = **0.0 seconds**, 0 GMV conflicts, and 0 status conflicts — exposing that **2,569** of the **3,702** duplicates were *not* byte-identical (they differed across `app` vs `legacy_pos` timestamp format or city spelling).
3. **Store-night cost completeness (`tests/test_metrics.py`):** Built an explicit `CROSS JOIN` of 16 night-enabled stores × 56 post-launch nights (`896` store-nights) and asserted `SUM(night_store_cost_inr) == SUM(night_store_cost_allocated_inr) == ₹20,60,800.00` (diff `₹0.0000`).
4. **Statistical cross-verification:** Primary ITT result was verified with Welch's t-test, Mann-Whitney U, and 4,000-resample non-parametric bootstrap 95% CIs. Order-level AOV/CM and weekly novelty slopes used customer-clustered OLS standard errors.
5. **Independent test suite:** `14 / 14` automated `pytest` tests verify cleaning, referential integrity, refund attribution, cost identities, business-question consistency, and experiment integrity.

## 3. Specific Mistakes Caught & Corrected During Execution

1. **Duplicate `city` column crash in cleaning pipeline:** During initial implementation of `src/cleaning/pipeline.py`, renaming `city_clean` to `city` without dropping the raw `city` column first created duplicate `city` column names (caught immediately by PyArrow on Parquet write). Fixed by dropping the raw `city` column after preserving `city_raw` and re-running the pipeline cleanly.
2. **Initial mental-math assumption on Mumbai's break-even after ending free delivery:** Before running `src/analytics/cfo_scenarios.py`, a rough quick estimate suggested *both* Bengaluru (45.0 orders/store-night) and Mumbai (40.1 orders/store-night) would immediately become profitable at the control-arm ₹25-fee variable CM (~₹62/order, break-even ~37.1 orders/store-night). **Why that was wrong:** 45.0 and 40.1 are *experiment-average* densities inflated by the **free-delivery arm's +14.85% lift**. Once you project **control-arm volume** (no free delivery), Mumbai drops from 40.1 to **36.7 orders/store-night** — *slightly below* its 37.1 break-even (**−₹6,135** over 8 weeks, though profitable at W16 steady-state volume: **+₹35,234**). Running the exact counterfactual query caught and corrected that nuance before writing the CFO memo.
3. **Avoided a refund-timestamp attribution trap:** Initial inspection of raw `orders.csv` showed orders extending into `2026-11-23 04:33 IST`, which could have mistakenly inflated Day-57 / Hour-4 counts. Forensic inspection revealed every `-R` refund row is stamped exactly **+6.0 hours** after its original order. Linking refunds by `base_order_id` attributed every refund to its original order's date, hour, city, and experiment arm.
4. **Avoided a misleading SLA headline:** A superficial reading of Q5 ("Night on-time 80.3% vs Day 66.6%") suggests night operations are faster. Inspecting `delivered_minutes` vs `promised_minutes` revealed night deliveries are actually **3.4 minutes slower** (12.51 vs 9.12 min) and only score higher because night carries a **15-minute SLA** vs day's **10-minute SLA**.

## 4. Assumptions Manually Reviewed

- **Primary CM formula:** Used the exact `cost_sheet.json` formula (`0.22 × (GMV − discount) + delivery_fee − rider − packaging − store`), while also disclosing refund-adjusted and worst-case full-refund sensitivities.
- **Duplicate-removal ordering:** Deduplicated on `order_id` first (`3,702` total rows removed), transparently breaking out `3,685` non-test duplicates and `17` test duplicates.
- **Store consolidation retention:** Scenario 2 models both `100%` and conservative `85%` demand retention when cutting Gurugram & Hyderabad from 4 → 2 stores, and explicitly discloses the break-even retention risk (~78%) in the CFO memo.
- **Account tenure imbalance:** Flagged the `2.95-day` tenure difference (`p = 0.0088` on `n = 42,000`) honestly rather than hiding it, noting it is `<1.2%` and practically negligible while all pre-launch behavioral metrics balance tightly (`p > 0.48`).
