# Technical Architecture — Zippto Night Owl Analytics

## High-Level Data Flow

```text
data/raw/zippto_night_owl_v1.1.zip
        │  (preserved untouched; extracted to data/raw/extracted/)
        ▼
src/ingestion/          → Inventory, schema profiling, raw load
        │
        ▼
data/staging/           → Audited staging Parquet tables (raw + quality flags)
        │
        ▼
src/cleaning/           → Deterministic cleaning pipeline:
        │                  • City name normalization
        │                  • Mixed UTC/IST timestamp detection & IST normalization
        │                  • Order deduplication (with removed-row audit table)
        │                  • Refund linking & reconciliation
        │                  • Test-order exclusion
        │                  • Delivery status classification
        ▼
data/processed/         → Cleaned Parquet tables + DuckDB star schema (`zippto.duckdb`)
        │
        ├── sql/staging/, sql/marts/, sql/business_questions/
        ├── src/analytics/      → Unit economics & 12 business questions
        ├── src/experiments/    → Balance checks, SRM, ITT, bootstrap CIs, novelty effect
        ├── src/forecasting/    → 4-week night demand forecasting & time-series CV
        ├── notebooks/          → Exploratory, DQ, Unit Economics, Experiment notebooks
        ├── reports/            → Markdown reports, JSON outputs, CFO Memo PDF
        └── dashboard/          → Multi-page Streamlit + Plotly app with DuckDB cache
```

## Key Engineering Principles

1. **Raw immutability:** Raw files in `data/raw/` are never modified or overwritten.
2. **Auditability:** Every cleaning step logs before/after row counts, rule identifiers, and affected sample keys into `data/processed/cleaning_audit.json` and `reports/data_quality_report.md`.
3. **Single source of truth for metrics:** All primary business metrics live in DuckDB SQL views/marts (`sql/marts/`) so notebooks, business questions, CFO memo, and dashboard always agree.
4. **No hardcoded analytical numbers:** Every report table, test assertion against reconciliation invariants, and dashboard KPI queries the live processed dataset or generated machine-readable artifacts.
5. **Reproducibility:** Deterministic random seeds for bootstrap intervals and forecasting; pinned dependencies in `requirements.txt`.
