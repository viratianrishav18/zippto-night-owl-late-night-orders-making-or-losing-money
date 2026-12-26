# Data Quality Audit Report — Zippto Night Owl Analytics

**Source:** `data/raw/extracted/orders.csv` (340,249 raw rows) + 6 supporting dimension/cost files.  
**Pipeline:** `src/cleaning/pipeline.py` → audited output `data/processed/cleaning_audit.json`.

## 1. End-to-End Row Reconciliation

| Step | Rows Affected | Remaining Rows | Rule / Notes |
|---|---:|---:|---|
| Raw `orders.csv` | — | **340,249** | Preserved untouched in `data/raw/extracted/` |
| Remove duplicate `order_id` rows | −3,702 | 336,547 | 3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED (3,685 non-test + 17 test) |
| Remove QA test orders | −900 | 335,647 | 100% match `is_test = True`, `customer_id = 'C_TEST_QA'`, `gmv = ₹1.00` (870 DELIVERED, 30 CANCELLED) |
| Separate & link refund rows | −10,005 | 325,642 | All `-R` rows match a unique `DELIVERED` base `order_id` (0 unmatched) |
| Exclude cancelled orders | −8,661 | **316,981** | Primary analytical table: cleaned `DELIVERED` orders across all 16 weeks |

Breakdown of cleaned delivered orders:
- Pre-launch (W1–W8, `2026-08-03` to `2026-09-27 IST`): **143,255** (100% Day)
- Post-launch (W9–W16, `2026-09-28` to `2026-11-22 IST`): **173,726** (**144,383** Day + **29,343** Night)

## 2. Discovered & Remediated Data Quality Issues

### A. Mixed UTC and IST Timestamps
- **102,224 raw rows (30.04%)** were stamped in **UTC** (trailing `Z`, `source_system = 'legacy_pos'`).
- **238,025 raw rows (69.96%)** were stamped in naive **IST** (`source_system = 'app'`).
- All UTC rows were converted to IST (`+05:30`); original strings and `is_utc_raw` flags are preserved for auditing.
- Unparseable timestamps: **0**.
- After conversion, cleaned delivered order range is **2026-08-03 06:00:31 IST** to **2026-11-22 23:59:33 IST** (exact 16 weeks, zero spurious orders at hours 04:00–05:59).

### B. City Spelling & Whitespace Inconsistencies
- **13 raw variants** collapsed cleanly to **4 canonical cities**, affecting **102,359 raw rows (30.08%)**.
- Note trailing whitespace on `"bengaluru "` and `"hyderabad "`.

| Canonical City | Raw Variant | Raw Rows |
|---|---|---:|
| Bengaluru | `Bengaluru` | 80,300 |
| Bengaluru | `bengaluru ` (trailing space) | 11,624 |
| Bengaluru | `Bangalore` | 11,578 |
| Bengaluru | `BLR` | 11,501 |
| Gurugram | `Gurugram` | 42,640 |
| Gurugram | `Gurgaon` | 9,228 |
| Gurugram | `gurugram` | 9,088 |
| Hyderabad | `Hyderabad` | 42,111 |
| Hyderabad | `hyderabad ` (trailing space) | 9,041 |
| Hyderabad | `Hyd` | 9,035 |
| Mumbai | `Mumbai` | 72,839 |
| Mumbai | `Bombay` | 15,687 |
| Mumbai | `mumbai` | 15,577 |

- Unmapped values: **0**.
- Mismatches vs `stores.city` after cleaning: **0**.
- Mismatches vs `customers.city` after cleaning: **0**.

### C. Duplicate Order Rows
- Exact byte-identical duplicate rows: **1,133**.
- Total duplicate `order_id` rows removed: **3,702** (because **1,547** duplicate IDs had one `app` copy and one `legacy_pos` copy, and **1,794** differed in city spelling!).
- Crucially, after UTC→IST conversion and city normalization, **0 duplicate `order_id` pairs had any timestamp, GMV, or status conflict** (max IST timestamp diff = **0.0 seconds**).
- Deduplication deterministically prioritizes `source_system = 'app'`, then canonical city spelling, then original row index.

### D. QA Test Orders & `discount > gmv`
- **917 raw rows** (`900` unique `order_id`s) had `is_test = True`, `customer_id = 'C_TEST_QA'`, and `gmv = ₹1.00`.
- **All 171** non-refund rows where `discount > gmv` were QA test orders; after test removal, `discount > gmv` count = **0**.

### E. Refund Representation & Linking
- **10,128 raw refund rows** (`10,005` unique `-R` IDs) with negative `gmv` values ranging from 20% to 100% of original order GMV (median 60%).
- **100%** matched an original `DELIVERED` order when stripping the `-R` suffix (**0 unmatched**).
- Every refund timestamp is exactly **+6.0 hours** after the original order timestamp; therefore refunds are linked to the **original order's date, hour, night/day bucket, city, store, and experiment group** to avoid misclassifying late-evening order refunds into night hours.
- Total linked refunds: **₹33,74,553.45** across all 16 weeks (**₹18,82,781.03** post-launch across **5,677** refunded delivered orders).

### F. Store-Night Cost Completeness
- Post-launch calendar nights: **56** (`2026-09-28` to `2026-11-22`).
- Night-enabled stores: **16** (4 per city).
- Total store-nights in `CROSS JOIN` grid: **896** (`₹2,300 × 896 = ₹20,60,800.00`).
- Zero-order store-nights observed: **0** (min = 10, median = 31.0, max = 66 delivered orders per store-night).
- Reconciliation diff (total fixed cost − sum of allocated per-order costs): **₹0.0000**.

### G. Referential Integrity (After Cleaning)
- `fact_orders.customer_id` missing in `dim_customers`: **0**
- `fact_orders.customer_id` missing in `fact_experiment_assignments`: **0**
- `fact_orders.store_id` missing in `dim_stores`: **0**
- `fact_orders.rider_id` missing in `dim_riders`: **0**
- Night orders assigned to non-night-enabled stores: **0**
