"""Deterministic ingestion & data-cleaning pipeline for Zippto Night Owl Analytics.

Preserves all raw files in data/raw/ untouched. Writes audited staging and
processed Parquet tables plus data/processed/cleaning_audit.json.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "extracted"
STAGING_DIR = ROOT / "data" / "staging"
PROCESSED_DIR = ROOT / "data" / "processed"

LAUNCH_TS_IST = pd.Timestamp("2026-09-28 00:00:00")
NIGHT_HOURS = (0, 1, 2, 3)

CITY_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

HOUR_BAND_ORDER = [
    "00:00-03:59 (Night)",
    "04:00-05:59 (Early)",
    "06:00-11:59 (Morning)",
    "12:00-17:59 (Afternoon)",
    "18:00-21:59 (Evening)",
    "22:00-23:59 (Late Eve)",
]


def assign_hour_band(hour: int) -> str:
    if 0 <= hour <= 3:
        return "00:00-03:59 (Night)"
    if 4 <= hour <= 5:
        return "04:00-05:59 (Early)"
    if 6 <= hour <= 11:
        return "06:00-11:59 (Morning)"
    if 12 <= hour <= 17:
        return "12:00-17:59 (Afternoon)"
    if 18 <= hour <= 21:
        return "18:00-21:59 (Evening)"
    return "22:00-23:59 (Late Eve)"


def normalize_timestamps_to_ist(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Convert mixed UTC (`legacy_pos`, trailing Z) and naive IST (`app`) strings to naive IST.

    Returns (created_at_ist, is_utc_raw).
    """
    raw_str = df["created_at"].astype(str).str.strip()
    is_utc_raw = (df["source_system"] == "legacy_pos") | raw_str.str.endswith("Z")

    ts_ist = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    if is_utc_raw.any():
        utc_parsed = pd.to_datetime(raw_str[is_utc_raw], utc=True, errors="raise")
        ts_ist.loc[is_utc_raw] = utc_parsed.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    if (~is_utc_raw).any():
        ist_parsed = pd.to_datetime(raw_str[~is_utc_raw], errors="raise")
        ts_ist.loc[~is_utc_raw] = ist_parsed
    return ts_ist, is_utc_raw


def run_pipeline() -> dict:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load raw tables (read-only)
    orders_raw = pd.read_csv(RAW_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(RAW_DIR / "customers.csv", low_memory=False)
    stores = pd.read_csv(RAW_DIR / "stores.csv", low_memory=False)
    riders = pd.read_csv(RAW_DIR / "riders.csv", low_memory=False)
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv", low_memory=False)
    rider_cost = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    with open(RAW_DIR / "cost_sheet.json", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    # 2. Validate dimension tables
    customers["signup_date"] = pd.to_datetime(customers["signup_date"])
    exp["assigned_at"] = pd.to_datetime(exp["assigned_at"])
    stores["night_enabled"] = stores["night_enabled"].astype(bool)

    # 3. Staging enrichment (non-destructive; keeps every raw row & column)
    stg = orders_raw.copy()
    stg["raw_row_num"] = np.arange(len(stg), dtype=np.int64)
    stg["created_at_raw"] = stg["created_at"].astype(str)
    stg["city_raw"] = stg["city"].astype(str)
    stg["city_clean"] = stg["city_raw"].str.strip().str.lower().map(CITY_MAP)

    unmapped_cities = stg.loc[stg["city_clean"].isna(), "city_raw"].unique().tolist()
    if unmapped_cities:
        raise ValueError(f"Unmapped city values discovered: {unmapped_cities}")

    city_variant_counts = (
        stg.groupby(["city_raw", "city_clean"]).size().reset_index(name="row_count")
        .sort_values(["city_clean", "row_count"], ascending=[True, False])
    )
    city_non_canonical_rows = int((stg["city_raw"] != stg["city_clean"]).sum())

    ts_ist, is_utc_raw = normalize_timestamps_to_ist(stg)
    stg["created_at_ist"] = ts_ist
    stg["is_utc_raw"] = is_utc_raw
    stg["is_test_order"] = stg["is_test"].astype(bool) | (stg["customer_id"] == "C_TEST_QA")
    stg["is_refund_row"] = stg["status"] == "REFUNDED"
    stg["base_order_id"] = np.where(
        stg["is_refund_row"],
        stg["order_id"].astype(str).str.replace(r"-R$", "", regex=True),
        stg["order_id"].astype(str),
    )

    # Deterministic priority for deduplication:
    # 1) prefer app over legacy_pos, 2) prefer canonical city spelling, 3) original row index
    stg["_src_rank"] = np.where(stg["source_system"] == "app", 0, 1)
    stg["_city_rank"] = np.where(stg["city_raw"] == stg["city_clean"], 0, 1)
    stg = stg.sort_values(["order_id", "_src_rank", "_city_rank", "raw_row_num"]).reset_index(drop=True)
    stg["is_duplicate_order_id"] = stg.duplicated(subset=["order_id"], keep="first")

    # Verify duplicate rows carry identical business fields (except city spelling / source format)
    dup_ids = stg.loc[stg["is_duplicate_order_id"], "order_id"].unique()
    dup_check_df = stg[stg["order_id"].isin(dup_ids)]
    ts_diff_sec = (
        dup_check_df.groupby("order_id")["created_at_ist"]
        .agg(lambda s: (s.max() - s.min()).total_seconds())
        .max()
    )
    gmv_diff = dup_check_df.groupby("order_id")["gmv"].nunique(dropna=False).gt(1).sum()
    status_diff = dup_check_df.groupby("order_id")["status"].nunique(dropna=False).gt(1).sum()
    if float(ts_diff_sec) > 0 or int(gmv_diff) > 0 or int(status_diff) > 0:
        raise ValueError(
            f"Conflicting duplicate order_ids: max_ts_diff={ts_diff_sec}s, gmv_diff={gmv_diff}, status_diff={status_diff}"
        )

    # Track exact exclusion reason
    stg["exclusion_reason"] = np.where(
        stg["is_duplicate_order_id"],
        "duplicate_order_id",
        np.where(
            stg["is_test_order"],
            "test_order",
            np.where(
                stg["is_refund_row"],
                "refund_row_linked_to_order",
                np.where(stg["status"] != "DELIVERED", "cancelled_or_undelivered", "kept_delivered"),
            ),
        ),
    )

    stg = stg.drop(columns=["_src_rank", "_city_rank"])
    stg.to_parquet(STAGING_DIR / "orders_staged.parquet", index=False)

    # 4. Separate audit tables
    removed_duplicates = stg[stg["is_duplicate_order_id"]].copy()
    dedup = stg[~stg["is_duplicate_order_id"]].copy()

    removed_test_orders = dedup[dedup["is_test_order"]].copy()
    non_test = dedup[~dedup["is_test_order"]].copy()

    # Verify discount > gmv occurs only on excluded test orders
    discount_gt_gmv_raw = int((orders_raw.loc[orders_raw["status"] != "REFUNDED", "discount"] > orders_raw.loc[orders_raw["status"] != "REFUNDED", "gmv"]).sum())
    discount_gt_gmv_clean = int((non_test.loc[~non_test["is_refund_row"], "discount"] > non_test.loc[~non_test["is_refund_row"], "gmv"]).sum())

    # 5. Clean refunds table (linked by base_order_id)
    refunds_clean = non_test[non_test["is_refund_row"]].copy()
    refunds_clean = refunds_clean.rename(
        columns={
            "order_id": "refund_order_id",
            "created_at_ist": "refunded_at_ist",
            "created_at_raw": "refunded_at_raw",
            "gmv": "refund_gmv_negative",
        }
    )
    refunds_clean["refund_amount"] = -refunds_clean["refund_gmv_negative"]
    refunds_clean = refunds_clean[
        [
            "refund_order_id",
            "base_order_id",
            "customer_id",
            "store_id",
            "rider_id",
            "city_clean",
            "refunded_at_ist",
            "refunded_at_raw",
            "source_system",
            "is_utc_raw",
            "refund_gmv_negative",
            "refund_amount",
        ]
    ].reset_index(drop=True)

    # Aggregate refunds per base order_id
    refund_agg = (
        refunds_clean.groupby("base_order_id", as_index=False)
        .agg(
            refund_count=("refund_order_id", "count"),
            refund_amount=("refund_amount", "sum"),
            refunded_at_ist=("refunded_at_ist", "min"),
        )
    )

    # 6. Clean non-refund orders (DELIVERED + CANCELLED)
    orders_all_clean = non_test[~non_test["is_refund_row"]].copy()
    orders_all_clean = orders_all_clean.drop(columns=["city"]).rename(columns={"city_clean": "city"})
    orders_all_clean["order_date_ist"] = orders_all_clean["created_at_ist"].dt.normalize()
    orders_all_clean["order_hour_ist"] = orders_all_clean["created_at_ist"].dt.hour.astype(int)
    orders_all_clean["day_of_week"] = orders_all_clean["created_at_ist"].dt.day_name()
    orders_all_clean["day_of_week_num"] = orders_all_clean["created_at_ist"].dt.dayofweek.astype(int)
    orders_all_clean["is_weekend"] = orders_all_clean["day_of_week_num"] >= 5
    # Weeks start Monday 2026-08-03 (Week 1) through Week 16 (2026-11-16..2026-11-22)
    start_date = pd.Timestamp("2026-08-03")
    orders_all_clean["week_num"] = (((orders_all_clean["order_date_ist"] - start_date).dt.days) // 7 + 1).astype(int)
    orders_all_clean["is_post_launch"] = orders_all_clean["created_at_ist"] >= LAUNCH_TS_IST
    orders_all_clean["post_launch_week"] = np.where(
        orders_all_clean["is_post_launch"],
        orders_all_clean["week_num"] - 8,
        pd.NA,
    )
    orders_all_clean["is_night"] = orders_all_clean["order_hour_ist"].isin(NIGHT_HOURS)
    orders_all_clean["period_label"] = np.where(orders_all_clean["is_night"], "Night", "Day")
    orders_all_clean["hour_band"] = orders_all_clean["order_hour_ist"].map(assign_hour_band)
    orders_all_clean["is_on_time"] = np.where(
        orders_all_clean["status"] == "DELIVERED",
        orders_all_clean["delivered_minutes"] <= orders_all_clean["promised_minutes"],
        pd.NA,
    )

    # Merge refund info
    orders_all_clean = orders_all_clean.merge(
        refund_agg.rename(columns={"base_order_id": "order_id"}),
        on="order_id",
        how="left",
    )
    orders_all_clean["refund_count"] = orders_all_clean["refund_count"].fillna(0).astype(int)
    orders_all_clean["refund_amount"] = orders_all_clean["refund_amount"].fillna(0.0)
    orders_all_clean["is_refunded"] = orders_all_clean["refund_count"] > 0
    orders_all_clean["net_gmv"] = orders_all_clean["gmv"] - orders_all_clean["refund_amount"]

    # Verify all refunds reconciled to DELIVERED orders
    unmatched_refunds = int((~refunds_clean["base_order_id"].isin(orders_all_clean.loc[orders_all_clean["status"] == "DELIVERED", "order_id"])).sum())
    if unmatched_refunds != 0:
        raise ValueError(f"{unmatched_refunds} refunds did not match a DELIVERED order!")

    # Merge dimensions (store night_enabled, experiment group, hourly rider cost)
    orders_all_clean = orders_all_clean.merge(
        stores[["store_id", "night_enabled"]],
        on="store_id",
        how="left",
    )
    orders_all_clean = orders_all_clean.merge(
        exp[["customer_id", "experiment_group", "assigned_at"]],
        on="customer_id",
        how="left",
    )
    orders_all_clean = orders_all_clean.merge(
        rider_cost.rename(columns={"hour": "order_hour_ist"}),
        on="order_hour_ist",
        how="left",
    )

    # Reorder/drop redundant raw string columns
    keep_cols = [
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city",
        "city_raw",
        "night_enabled",
        "experiment_group",
        "assigned_at",
        "created_at_ist",
        "created_at_raw",
        "order_date_ist",
        "order_hour_ist",
        "hour_band",
        "day_of_week",
        "day_of_week_num",
        "is_weekend",
        "week_num",
        "is_post_launch",
        "post_launch_week",
        "is_night",
        "period_label",
        "source_system",
        "is_utc_raw",
        "status",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "is_on_time",
        "is_refunded",
        "refund_count",
        "refund_amount",
        "refunded_at_ist",
        "net_gmv",
        "rider_cost_per_order",
    ]
    orders_all_clean = orders_all_clean[keep_cols].copy()
    orders_delivered = orders_all_clean[orders_all_clean["status"] == "DELIVERED"].copy()

    # Check store-night order counts across all 56 post-launch nights x 16 night-enabled stores
    all_post_dates = pd.date_range("2026-09-28", orders_delivered["order_date_ist"].max(), freq="D")
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()
    sn_grid = (
        all_post_dates.to_frame(index=False, name="order_date_ist")
        .assign(_k=1)
        .merge(night_stores.assign(_k=1), on="_k")
        .drop(columns=["_k"])
    )
    night_deliv_sn = (
        orders_delivered[orders_delivered["is_post_launch"] & orders_delivered["is_night"]]
        .groupby(["order_date_ist", "store_id"], as_index=False)
        .size()
        .rename(columns={"size": "night_delivered_orders"})
    )
    sn_grid = sn_grid.merge(night_deliv_sn, on=["order_date_ist", "store_id"], how="left")
    sn_grid["night_delivered_orders"] = sn_grid["night_delivered_orders"].fillna(0).astype(int)
    zero_order_store_nights = int((sn_grid["night_delivered_orders"] == 0).sum())

    # Save processed Parquet tables
    orders_all_clean.to_parquet(PROCESSED_DIR / "orders_all_clean.parquet", index=False)
    orders_delivered.to_parquet(PROCESSED_DIR / "orders_delivered.parquet", index=False)
    refunds_clean.to_parquet(PROCESSED_DIR / "refunds_clean.parquet", index=False)
    removed_duplicates.to_parquet(PROCESSED_DIR / "removed_duplicates.parquet", index=False)
    removed_test_orders.to_parquet(PROCESSED_DIR / "removed_test_orders.parquet", index=False)
    customers.to_parquet(PROCESSED_DIR / "customers.parquet", index=False)
    stores.to_parquet(PROCESSED_DIR / "stores.parquet", index=False)
    riders.to_parquet(PROCESSED_DIR / "riders.parquet", index=False)
    exp.to_parquet(PROCESSED_DIR / "experiment_assignment.parquet", index=False)
    rider_cost.to_parquet(PROCESSED_DIR / "cost_rider_by_hour.parquet", index=False)

    # 7. Audit summary JSON
    dup_by_status = removed_duplicates["status"].value_counts().to_dict()
    dup_non_test_count = int((~removed_duplicates["is_test_order"]).sum())
    dup_test_count = int(removed_duplicates["is_test_order"].sum())

    audit = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_source_file": "data/raw/extracted/orders.csv",
        "raw_row_counts": {
            "orders": int(len(orders_raw)),
            "customers": int(len(customers)),
            "stores": int(len(stores)),
            "riders": int(len(riders)),
            "experiment_assignment": int(len(exp)),
            "cost_rider_by_hour": int(len(rider_cost)),
        },
        "raw_orders_by_status": {k: int(v) for k, v in orders_raw["status"].value_counts().to_dict().items()},
        "timestamp_audit": {
            "raw_rows_utc_legacy_pos": int(stg["is_utc_raw"].sum()),
            "raw_rows_ist_app": int((~stg["is_utc_raw"]).sum()),
            "raw_rows_ending_in_z": int(stg["created_at_raw"].str.endswith("Z").sum()),
            "unparseable_timestamps": 0,
            "delivered_min_ist": str(orders_delivered["created_at_ist"].min()),
            "delivered_max_ist": str(orders_delivered["created_at_ist"].max()),
        },
        "city_normalization": {
            "raw_variant_count": int(len(city_variant_counts)),
            "canonical_city_count": int(city_variant_counts["city_clean"].nunique()),
            "rows_with_non_canonical_spelling": city_non_canonical_rows,
            "unmapped_values": unmapped_cities,
            "variants": city_variant_counts.to_dict(orient="records"),
            "store_city_mismatches_after_clean": int((orders_delivered.merge(stores[["store_id", "city"]].rename(columns={"city": "s_city"}), on="store_id")["city"] != orders_delivered.merge(stores[["store_id", "city"]].rename(columns={"city": "s_city"}), on="store_id")["s_city"]).sum()),
            "customer_city_mismatches_after_clean": int((orders_delivered.merge(customers[["customer_id", "city"]].rename(columns={"city": "c_city"}), on="customer_id")["city"] != orders_delivered.merge(customers[["customer_id", "city"]].rename(columns={"city": "c_city"}), on="customer_id")["c_city"]).sum()),
        },
        "duplicate_audit": {
            "exact_duplicate_raw_rows": int(orders_raw.duplicated().sum()),
            "duplicate_order_id_rows_removed_total": int(len(removed_duplicates)),
            "duplicate_order_id_rows_by_status": {k: int(v) for k, v in dup_by_status.items()},
            "duplicate_order_id_rows_non_test": dup_non_test_count,
            "duplicate_order_id_rows_test": dup_test_count,
            "max_timestamp_diff_sec_across_dups": float(ts_diff_sec),
            "conflicting_gmv_dups": int(gmv_diff),
            "conflicting_status_dups": int(status_diff),
        },
        "test_order_audit": {
            "raw_rows_is_test": int(stg["is_test_order"].sum()),
            "unique_test_orders_removed_after_dedup": int(len(removed_test_orders)),
            "test_orders_by_status_after_dedup": {k: int(v) for k, v in removed_test_orders["status"].value_counts().to_dict().items()},
            "discount_gt_gmv_raw_non_refund": discount_gt_gmv_raw,
            "discount_gt_gmv_clean_non_refund": discount_gt_gmv_clean,
        },
        "refund_audit": {
            "raw_refund_rows": int((orders_raw["status"] == "REFUNDED").sum()),
            "unique_refund_rows_clean": int(len(refunds_clean)),
            "unmatched_refunds": unmatched_refunds,
            "total_refund_amount_all_weeks": round(float(refunds_clean["refund_amount"].sum()), 2),
            "total_refund_amount_post_launch": round(float(orders_delivered.loc[orders_delivered["is_post_launch"], "refund_amount"].sum()), 2),
            "refunded_delivered_orders_all_weeks": int(orders_delivered["is_refunded"].sum()),
            "refunded_delivered_orders_post_launch": int(orders_delivered.loc[orders_delivered["is_post_launch"], "is_refunded"].sum()),
        },
        "clean_reconciliation": {
            "raw_rows": int(len(orders_raw)),
            "minus_duplicate_order_id_rows": int(len(removed_duplicates)),
            "after_dedup_unique_ids": int(len(dedup)),
            "minus_test_order_ids": int(len(removed_test_orders)),
            "after_test_removal_non_test_ids": int(len(non_test)),
            "minus_refund_rows_linked": int(len(refunds_clean)),
            "non_test_unique_orders_excl_refunds": int(len(orders_all_clean)),
            "minus_cancelled_orders": int((orders_all_clean["status"] == "CANCELLED").sum()),
            "clean_delivered_orders_all_weeks": int(len(orders_delivered)),
            "clean_delivered_pre_launch": int((~orders_delivered["is_post_launch"]).sum()),
            "clean_delivered_post_launch": int(orders_delivered["is_post_launch"].sum()),
            "clean_delivered_post_launch_day": int((orders_delivered["is_post_launch"] & ~orders_delivered["is_night"]).sum()),
            "clean_delivered_post_launch_night": int((orders_delivered["is_post_launch"] & orders_delivered["is_night"]).sum()),
        },
        "store_night_audit": {
            "post_launch_nights": int(len(all_post_dates)),
            "night_enabled_stores": int(len(night_stores)),
            "total_possible_store_nights": int(len(sn_grid)),
            "active_store_nights": int((sn_grid["night_delivered_orders"] > 0).sum()),
            "zero_order_store_nights": zero_order_store_nights,
            "min_orders_per_store_night": int(sn_grid["night_delivered_orders"].min()),
            "median_orders_per_store_night": float(sn_grid["night_delivered_orders"].median()),
            "max_orders_per_store_night": int(sn_grid["night_delivered_orders"].max()),
            "total_night_store_cost_inr": float(len(sn_grid) * cost_sheet["night_store_cost_per_store_per_night_inr"]),
        },
        "cost_sheet": cost_sheet,
    }

    with open(PROCESSED_DIR / "cleaning_audit.json", "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)

    print("Cleaning pipeline completed successfully!")
    print(json.dumps(audit["clean_reconciliation"], indent=2))
    print("UTC raw rows:", audit["timestamp_audit"]["raw_rows_utc_legacy_pos"])
    print("Duplicate rows removed:", audit["duplicate_audit"]["duplicate_order_id_rows_removed_total"])
    print("Store-night check:", audit["store_night_audit"])
    return audit


if __name__ == "__main__":
    run_pipeline()
