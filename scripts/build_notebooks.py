"""Programmatically build and execute the 4 reproducible analytical Jupyter notebooks."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"


def md(text: str):
    return nbf.v4.new_markdown_cell(text)


def code(src: str):
    return nbf.v4.new_code_cell(src)


def build_and_run(name: str, cells: list) -> None:
    nb = nbf.v4.new_notebook(cells=cells)
    nb.metadata["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }
    path = NB_DIR / name
    NB_DIR.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, path)

    ep = ExecutePreprocessor(timeout=120, kernel_name="python3")
    with open(path, encoding="utf-8") as f:
        nb_loaded = nbf.read(f, as_version=4)
    ep.preprocess(nb_loaded, {"metadata": {"path": str(NB_DIR)}})
    nbf.write(nb_loaded, path)
    print(f"Executed and saved {path}")


COMMON_SETUP = """from pathlib import Path
import json
import duckdb
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

ROOT = Path.cwd().parent
DB_PATH = ROOT / 'data' / 'processed' / 'zippto.duckdb'
REPORTS = ROOT / 'reports'
PROCESSED = ROOT / 'data' / 'processed'
con = duckdb.connect(str(DB_PATH), read_only=True)
print('Connected to DuckDB:', DB_PATH)
"""


def main() -> None:
    # 1. Exploratory Analysis
    build_and_run(
        "exploratory_analysis.ipynb",
        [
            md("# Zippto Night Owl — Exploratory Data Analysis\n\nHigh-level overview of the cleaned 16-week order warehouse (`fact_orders`), hourly demand shape, city mix, and operational SLA metrics."),
            code(COMMON_SETUP),
            code("""# Dataset inventory & high-level summary
tables = con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main' AND table_type='BASE TABLE' ORDER BY table_name").fetchall()
inv = pd.DataFrame([(t, con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]) for (t,) in tables], columns=['table', 'row_count'])
display(inv)"""),
            code("""# Pre-launch vs post-launch summary
summary = con.execute('''
    SELECT
        CASE WHEN is_post_launch THEN 'Post-Launch (W9-W16)' ELSE 'Pre-Launch (W1-W8)' END AS window,
        period_label,
        COUNT(*) AS orders,
        ROUND(SUM(gmv), 2) AS gross_gmv_inr,
        ROUND(AVG(gmv), 2) AS aov_inr,
        ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
        ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
        ROUND(AVG(promised_minutes), 2) AS avg_promised_min
    FROM fact_orders
    GROUP BY 1, 2
    ORDER BY 1, 2
''').df()
display(summary)"""),
            code("""# Hourly order curve (post-launch)
hourly = con.execute('''
    SELECT order_hour_ist AS hour, period_label, COUNT(*) AS orders, AVG(gmv) AS aov
    FROM fact_orders
    WHERE is_post_launch = TRUE
    GROUP BY 1, 2
    ORDER BY 1
''').df()
fig, ax = plt.subplots(figsize=(10, 4))
cols = ['#1E3A8A' if p == 'Night' else '#0D9488' for p in hourly['period_label']]
ax.bar(hourly['hour'], hourly['orders'], color=cols)
ax.set_title('Post-Launch Delivered Orders by Hour (IST)')
ax.set_xlabel('Hour of Day (IST)')
ax.set_ylabel('Delivered Orders')
ax.set_xticks(range(0, 24))
plt.tight_layout()
plt.show()
con.close()"""),
        ],
    )

    # 2. Data Quality
    build_and_run(
        "data_quality.ipynb",
        [
            md("# Zippto Night Owl — Data Quality & Reconciliation Audit\n\nQuantifies raw-to-clean row drops, mixed UTC/IST timestamps, city normalization, duplicates, QA test orders, and refund linkage."),
            code(COMMON_SETUP),
            code("""audit = json.loads((PROCESSED / 'cleaning_audit.json').read_text(encoding='utf-8'))
rec = pd.Series(audit['clean_reconciliation'], name='row_count').to_frame()
display(rec)"""),
            code("""print('UTC raw rows:', audit['timestamp_audit']['raw_rows_utc_legacy_pos'])
print('Duplicate order_id rows removed:', audit['duplicate_audit']['duplicate_order_id_rows_removed_total'])
print('Duplicate breakdown by status:', audit['duplicate_audit']['duplicate_order_id_rows_by_status'])
print('Test orders removed (unique):', audit['test_order_audit']['unique_test_orders_removed_after_dedup'])
print('Unmatched refunds:', audit['refund_audit']['unmatched_refunds'])
print('Store-nights costed:', audit['store_night_audit'])"""),
            code("""city_vars = pd.DataFrame(audit['city_normalization']['variants'])
display(city_vars)
# Verify zero conflicts after cleaning
checks = con.execute('''
    SELECT
        COUNT(*) AS delivered_orders,
        COUNT(DISTINCT order_id) AS unique_order_ids,
        SUM(CASE WHEN customer_id = 'C_TEST_QA' THEN 1 ELSE 0 END) AS test_leaks,
        SUM(CASE WHEN discount > gmv THEN 1 ELSE 0 END) AS disc_gt_gmv_leaks
    FROM fact_orders
''').df()
display(checks)
con.close()"""),
        ],
    )

    # 3. Unit Economics
    build_and_run(
        "unit_economics.ipynb",
        [
            md("# Zippto Night Owl — Unit Economics & Break-Even Analysis\n\nComputes net revenue, rider cost, packaging cost, and fixed night store operating cost across all **896 store-nights** (16 night-enabled stores × 56 post-launch nights)."),
            code(COMMON_SETUP),
            code("""ue = json.loads((REPORTS / 'unit_economics_summary.json').read_text(encoding='utf-8'))
display(pd.DataFrame(ue['by_period'])[['period_label', 'orders', 'aov', 'net_rev_per_order', 'rider_cost_per_order', 'pkg_cost_per_order', 'store_cost_per_order', 'variable_cm_per_order', 'full_cm_per_order', 'full_cm_refund_adj_per_order', 'full_cm']])"""),
            code("""city_ue = pd.DataFrame(ue['by_city_night'])
display(city_ue[['city', 'orders', 'orders_per_store_night', 'breakeven_orders_per_store_night', 'var_cm_per_order', 'store_cost_per_order', 'full_cm_per_order', 'total_full_cm']])
fig, ax = plt.subplots(figsize=(8, 4))
ax.bar(city_ue['city'], city_ue['full_cm_per_order'], color='#DC2626')
ax.axhline(0, color='#334155', linewidth=1)
ax.set_title('Contribution Margin per Night Order by City (INR)')
ax.set_ylabel('CM / Order (₹)')
plt.tight_layout()
plt.show()"""),
            code("""# CFO turnaround scenarios
sc = json.loads((REPORTS / 'cfo_scenarios.json').read_text(encoding='utf-8'))
display(pd.DataFrame(sc['by_city'])[['city', 'actual_full_cm', 'ctrl_var_cm_per_order', 'breakeven_orders_at_25_fee', 's1_orders_per_sn', 's1_full_cm_8wk', 's2_stores', 's2_full_cm_8wk_100ret', 's2_full_cm_8wk_85ret']])
print('Portfolio totals (8-week INR):')
for k, v in sc['totals'].items():
    print(f'  {k}: ₹{v:+,.2f}')
con.close()"""),
        ],
    )

    # 4. Experiment Analysis
    build_and_run(
        "experiment_analysis.ipynb",
        [
            md("# Zippto Night Owl — Randomized Free-Delivery Experiment Analysis\n\nFull Intention-to-Treat (ITT) analysis across all **42,000** assigned users (`free_delivery`: 21,098 vs `control`: 20,902), including SRM, covariate balance, bootstrap 95% CIs, user-clustered SEs, and weekly novelty-effect decay."),
            code(COMMON_SETUP),
            code("""exp = json.loads((REPORTS / 'experiment_results.json').read_text(encoding='utf-8'))
print('SRM:', exp['srm'])
print('City balance:', {k: exp['city_balance'][k] for k in ['chi2', 'p_value', 'passed']})
display(pd.DataFrame(exp['covariate_balance'])[['label', 'mean_treat', 'mean_control', 'diff', 'p_value_welch']])"""),
            code("""print('PRIMARY ITT OUTCOME:')
print(exp['primary_outcome'])
display(pd.DataFrame(exp['secondary_continuous'])[['label', 'mean_treat', 'mean_control', 'diff', 'lift_pct', 'p_value_welch', 'significant_005']])
display(pd.DataFrame(exp['order_level_clustered']))"""),
            code("""wk = pd.DataFrame(exp['weekly_effects'])
display(wk[['calendar_week', 'orders_treat', 'orders_control', 'lift_pct', 'p_value', 'conv_treat_pct', 'conv_control_pct', 'var_cm_diff']])
print('Novelty test:', exp['novelty_test'])

fig, ax = plt.subplots(figsize=(8.5, 4))
cols = ['#1E3A8A' if p < 0.05 else '#94A3B8' for p in wk['p_value']]
ax.bar([f'W{w}' for w in wk['calendar_week']], wk['lift_pct'], color=cols)
ax.axhline(0, color='#334155', linewidth=1)
ax.set_title('Weekly Free-Delivery Lift Collapse (Novelty Decay, W9–W16)')
ax.set_ylabel('Night Orders per User Lift (%)')
plt.tight_layout()
plt.show()
con.close()"""),
        ],
    )


if __name__ == "__main__":
    main()
