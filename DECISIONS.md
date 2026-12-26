# Technical & Analytical Decisions Log

## D-001: Project Root Location & Repository Layout
- **Date:** 2026-12-26
- **Decision:** Place the project directly inside `c:\Users\royal\OneDrive\Desktop\india_ai` following the layered analytics layout.
- **Reason:** Aligns Git root, IDE workspace, and relative paths cleanly.
- **Impact:** All scripts resolve paths via `pathlib.Path(__file__).resolve()`.

## D-002: Core Technology Stack
- **Date:** 2026-12-26
- **Decision:** Python 3.10 + Pandas/PyArrow + DuckDB 1.5.6 + SciPy/Statsmodels + scikit-learn + Streamlit 1.65 + Plotly 7.3 + ReportLab 5.1 + pytest 9.2.
- **Reason:** Low memory footprint, ultra-fast DuckDB analytical SQL on ~340k rows, zero external DB infrastructure, reliable Windows PDF rendering.

## D-003: Isolated `.venv` via `uv`
- **Date:** 2026-12-26
- **Decision:** Created project-local `.venv` with pinned `requirements.txt`.
- **Reason:** Avoids mutating global Python packages and ensures full reproducibility.

## D-004: Primary Revenue Formula & Refund Attribution
- **Date:** 2026-12-26
- **Decision:** Use the exact `cost_sheet.json` formula (`net_revenue = 0.22 * (gmv - discount) + delivery_fee`) as primary, plus two disclosed sensitivities (`refund_adj` and `full_refund`). Link `-R` refund rows to original orders via `base_order_id` rather than using the refund's `+6.0h` shifted timestamp.
- **Reason:** Prevents misclassifying late-evening order refunds into night hours and matches official specification while giving the CFO full downside visibility.

## D-005: Deterministic Deduplication Priority
- **Date:** 2026-12-26
- **Decision:** Deduplicate on `order_id` first (`3,702` extra rows removed: `3,685` non-test + `17` test), preferring `source_system = 'app'`, then canonical city spelling, then row order.
- **Reason:** Verified 0.0 s IST timestamp diff, 0 GMV conflicts, and 0 status conflicts across all duplicate pairs.

## D-006: Unicode DejaVu Sans Font in ReportLab PDF
- **Date:** 2026-12-26
- **Decision:** Embed Matplotlib's bundled `DejaVuSans.ttf` / `DejaVuSans-Bold.ttf` with `registerFontFamily` inside ReportLab.
- **Reason:** Built-in Helvetica lacked the `₹` (U+20B9) glyph and rendered black squares; DejaVu Sans renders crisp `₹`, `−`, and bold inline text portably on every OS.

## D-007: Read-Only Safe "Ask the Data" Explorer
- **Date:** 2026-12-26
- **Decision:** Expose curated, parameterized read-only SQL queries displaying both metric definitions and exact DuckDB SQL instead of free-form LLM-generated SQL.
- **Reason:** Eliminates arbitrary/destructive SQL risk and guarantees metric consistency.
