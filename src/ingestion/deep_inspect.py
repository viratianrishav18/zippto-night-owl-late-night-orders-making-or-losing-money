"""Deep forensic inspection of subtle data quality patterns in raw orders."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "extracted"

CITY_MAP = {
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


def parse_to_ist(df: pd.DataFrame) -> pd.Series:
    raw = df["created_at"].astype(str).str.strip()
    is_utc = df["source_system"] == "legacy_pos"
    out = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    # legacy_pos timestamps end with Z (UTC) -> convert to IST (+05:30)
    utc_dt = pd.to_datetime(raw[is_utc], utc=True, errors="coerce")
    out.loc[is_utc] = utc_dt.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    # app timestamps are naive IST
    app_dt = pd.to_datetime(raw[~is_utc], errors="coerce")
    out.loc[~is_utc] = app_dt
    return out


def main() -> None:
    orders = pd.read_csv(RAW_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(RAW_DIR / "customers.csv", low_memory=False)
    stores = pd.read_csv(RAW_DIR / "stores.csv", low_memory=False)
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv", low_memory=False)

    orders["city_norm"] = orders["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
    orders["ts_ist"] = parse_to_ist(orders)
    orders["hour_ist"] = orders["ts_ist"].dt.hour
    orders["date_ist"] = orders["ts_ist"].dt.date
    orders["is_utc"] = orders["source_system"] == "legacy_pos"
    orders["ends_z"] = orders["created_at"].astype(str).str.endswith("Z")

    print("=== 1. UTC CHECK: source_system vs ends_with_Z vs format ===")
    print(pd.crosstab(orders["source_system"], orders["ends_z"]))
    print(f"Null parsed timestamps: {orders['ts_ist'].isna().sum()}")
    print(f"IST timestamp range: {orders['ts_ist'].min()} -> {orders['ts_ist'].max()}")

    print("\n=== 2. TEST ORDERS CHECK ===")
    print(pd.crosstab(orders["is_test"], orders["customer_id"] == "C_TEST_QA"))
    print("Low GMV (< 20) orders:")
    low_gmv = orders[(orders["status"] != "REFUNDED") & (orders["gmv"] < 20)]
    print(f"  count={len(low_gmv):,}, is_test counts={low_gmv['is_test'].value_counts().to_dict()}")
    print(low_gmv.head(10)[["order_id", "customer_id", "store_id", "created_at", "status", "gmv", "discount", "delivery_fee", "is_test"]].to_string())
    print("Exact GMV == 1.00 count:", (orders["gmv"] == 1.0).sum(), "by is_test:", orders.loc[orders["gmv"] == 1.0, "is_test"].value_counts().to_dict())
    print("is_test status breakdown:", orders.loc[orders["is_test"], "status"].value_counts().to_dict())
    print("is_test exact dup count:", orders.loc[orders["is_test"]].duplicated().sum(), "dup order_id:", orders.loc[orders["is_test"], "order_id"].duplicated().sum())
    print("is_test date range:", orders.loc[orders["is_test"], "ts_ist"].min(), "->", orders.loc[orders["is_test"], "ts_ist"].max())

    print("\n=== 3. REFUND LINKING CHECK ===")
    ref = orders[orders["status"] == "REFUNDED"].copy()
    non_ref = orders[orders["status"] != "REFUNDED"].copy()
    ref["base_order_id"] = ref["order_id"].str.replace(r"-R$", "", regex=True)
    print(f"Refund rows ending in -R: {ref['order_id'].str.endswith('-R').sum():,} / {len(ref):,}")
    print(f"Refund base_order_ids matching non-refund order_ids: {ref['base_order_id'].isin(non_ref['order_id']).sum():,} / {len(ref):,}")
    non_ref_unique_status = non_ref.drop_duplicates("order_id").set_index("order_id")["status"]
    ref["orig_status"] = ref["base_order_id"].map(non_ref_unique_status)
    print("Refund original order status:", ref["orig_status"].value_counts(dropna=False).to_dict())
    non_ref_gmv = non_ref.drop_duplicates("order_id").set_index("order_id")["gmv"]
    ref["orig_gmv"] = ref["base_order_id"].map(non_ref_gmv)
    ref["refund_ratio"] = (-ref["gmv"]) / ref["orig_gmv"]
    print("Refund ratio (-refund_gmv / orig_gmv) quantiles:")
    print(ref["refund_ratio"].quantile([0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0]).to_string())
    print("Refunds with is_test=True:", ref["is_test"].sum())
    print("Refunds with dup order_id:", ref["order_id"].duplicated().sum())
    print("Refunds with dup exact row:", ref.drop(columns=["base_order_id", "orig_status", "orig_gmv", "refund_ratio"]).duplicated().sum())

    # Compare refund ts_ist vs original order ts_ist
    orig_ts = non_ref.drop_duplicates("order_id").set_index("order_id")["ts_ist"]
    ref["orig_ts_ist"] = ref["base_order_id"].map(orig_ts)
    ref["delta_hours"] = (ref["ts_ist"] - ref["orig_ts_ist"]).dt.total_seconds() / 3600.0
    print("Refund delta_hours (refund ts - orig ts) quantiles:")
    print(ref["delta_hours"].quantile([0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0]).to_string())
    print("Sample refund + original pairs:")
    sample_ids = ref["base_order_id"].head(5).tolist()
    print(orders[orders["order_id"].isin(sample_ids) | orders["order_id"].isin([i + "-R" for i in sample_ids])].sort_values("order_id")[["order_id", "status", "created_at", "source_system", "ts_ist", "gmv", "discount", "delivery_fee"]].to_string())

    print("\n=== 4. DUPLICATE ORDER_ID FORENSICS ===")
    print("Total rows:", len(orders))
    print("Unique order_ids:", orders["order_id"].nunique())
    print("Extra rows (len - nunique(order_id)):", len(orders) - orders["order_id"].nunique())
    print("  Breakdown of extra order_id rows by status:")
    for st, g in orders.groupby("status"):
        print(f"    {st}: total={len(g):,}, unique_id={g['order_id'].nunique():,}, extra_rows={len(g) - g['order_id'].nunique():,}")
    # Check duplicate order_ids timestamp diffs
    dup_non_ref = non_ref[non_ref.duplicated("order_id", keep=False)].sort_values(["order_id", "source_system"])
    ts_span = dup_non_ref.groupby("order_id")["ts_ist"].agg(lambda s: (s.max() - s.min()).total_seconds())
    print("Duplicate non-ref ts_ist span (seconds) quantiles:")
    print(ts_span.quantile([0, 0.25, 0.5, 0.75, 0.9, 0.99, 1.0]).to_string())
    print("Number of dup non-ref order_ids with ts_ist diff > 0s:", (ts_span > 0).sum())
    print("Sample dup non-ref with ts_ist diff > 0s:")
    diff_ids = ts_span[ts_span > 0].index[:5]
    print(dup_non_ref[dup_non_ref["order_id"].isin(diff_ids)][["order_id", "city", "created_at", "source_system", "ts_ist", "status", "gmv", "is_test"]].to_string())
    # Check whether same order_id appears with app vs legacy_pos
    src_combo = dup_non_ref.groupby("order_id")["source_system"].agg(lambda s: "+".join(sorted(s.unique())))
    print("Dup non-ref source_system combinations:", src_combo.value_counts().to_dict())
    # Also check is_test dups
    dup_test = orders[orders["is_test"] & orders.duplicated("order_id", keep=False)]
    print(f"Dup test rows: {len(dup_test)} across {dup_test['order_id'].nunique()} order_ids")
    # Check numeric/column differences across ALL duplicate order_ids
    dup_all = orders[orders.duplicated("order_id", keep=False)]
    diff_summary = {}
    for col in orders.columns:
        if col in ("order_id", "ts_ist", "hour_ist", "date_ist", "is_utc", "ends_z"):
            continue
        nd = dup_all.groupby("order_id")[col].nunique(dropna=False).gt(1).sum()
        if nd > 0:
            diff_summary[col] = int(nd)
    print("Columns differing across ALL duplicate order_ids:", diff_summary)
    print("Sample dup refund order_ids:")
    dup_ref = ref[ref.duplicated("order_id", keep=False)].sort_values("order_id")
    print(dup_ref.head(6)[["order_id", "city", "created_at", "source_system", "ts_ist", "gmv", "is_test"]].to_string())

    print("\n=== 5. DEDUPED CLEAN DELIVERED CHECK ===")
    # Check both keep-app-first vs keep-first
    dedup = orders.sort_values(["order_id", "source_system"]).drop_duplicates("order_id", keep="first")
    print(f"Total unique order_ids: {len(dedup):,}")
    print(f"  is_test=True unique order_ids: {dedup['is_test'].sum():,}")
    clean = dedup[~dedup["is_test"]].copy()
    print(f"  non-test unique order_ids: {len(clean):,}")
    print("  status counts (non-test unique):", clean["status"].value_counts().to_dict())
    # Compare if we prefer 'app' over 'legacy_pos' for ts_ist when deduping
    clean_deliv = clean[clean["status"] == "DELIVERED"].copy()
    print("\n=== 6. DATE & HOUR DISTRIBUTION (CLEAN DELIVERED) ===")
    print("Min/Max ts_ist:", clean_deliv["ts_ist"].min(), "->", clean_deliv["ts_ist"].max())
    print("Orders by date (last 10 days):")
    print(clean_deliv.groupby("date_ist").size().tail(10).to_string())
    print("Orders by date (first 5 days):")
    print(clean_deliv.groupby("date_ist").size().head(5).to_string())

    launch = pd.Timestamp("2026-09-28 00:00:00")
    clean_deliv["post_launch"] = clean_deliv["ts_ist"] >= launch
    clean_deliv["is_night"] = clean_deliv["hour_ist"].isin([0, 1, 2, 3])
    print("\nPost-launch x Night:")
    print(pd.crosstab(clean_deliv["post_launch"], clean_deliv["is_night"], margins=True))

    print("\nOrders by hour_ist (pre-launch vs post-launch):")
    print(pd.crosstab(clean_deliv["hour_ist"], clean_deliv["post_launch"]).to_string())

    print("\n=== 7. STORE NIGHT-ENABLED CHECK ===")
    clean_deliv = clean_deliv.merge(stores.rename(columns={"city": "store_city"}), on="store_id", how="left")
    print("City mismatch (orders.city_norm != stores.city):", (clean_deliv["city_norm"] != clean_deliv["store_city"]).sum())
    print("Night orders x store night_enabled (post-launch):")
    post = clean_deliv[clean_deliv["post_launch"]]
    print(pd.crosstab(post["is_night"], post["night_enabled"], margins=True))

    print("\n=== 8. UNIQUE NIGHT DATES SINCE LAUNCH & ZERO-ORDER STORE-NIGHTS ===")
    night_post = post[post["is_night"]]
    print("Unique dates in night_post:", night_post["date_ist"].nunique(), "min:", night_post["date_ist"].min(), "max:", night_post["date_ist"].max())
    print("Unique dates in post (all hours):", post["date_ist"].nunique(), "min:", post["date_ist"].min(), "max:", post["date_ist"].max())
    all_nights = pd.date_range("2026-09-28", post["date_ist"].max(), freq="D").date
    print(f"Calendar nights 2026-09-28..{post['date_ist'].max()}: {len(all_nights)}")
    night_stores = stores[stores["night_enabled"]]["store_id"].tolist()
    print(f"Night-enabled stores: {len(night_stores)}")
    print(f"Total possible store-nights: {len(all_nights) * len(night_stores)}")
    active_sn = night_post.groupby(["date_ist", "store_id"]).size()
    print(f"Active store-nights (>0 orders): {len(active_sn)}")
    print(f"Zero-order store-nights: {len(all_nights) * len(night_stores) - len(active_sn)}")
    # Check orders on 2026-11-23
    print("Orders on 2026-11-23 by hour:")
    print(clean_deliv[clean_deliv["date_ist"].astype(str) == "2026-11-23"]["hour_ist"].value_counts().sort_index().to_dict())
    print("Orders on 2026-11-22 by hour:")
    print(clean_deliv[clean_deliv["date_ist"].astype(str) == "2026-11-22"]["hour_ist"].value_counts().sort_index().to_dict())

    print("\n=== 9. PROMO CODE, DISCOUNT & DELIVERY FEE ===")
    post = post.merge(exp, on="customer_id", how="left")
    print("Delivery fee by post_launch x is_night x experiment_group:")
    print(post.groupby(["is_night", "experiment_group"])["delivery_fee"].value_counts().to_string())
    print("\nPre-launch delivery fee counts:")
    print(clean_deliv[~clean_deliv["post_launch"]]["delivery_fee"].value_counts().to_string())
    print("\nPromo code by is_night (post-launch):")
    print(pd.crosstab(post["promo_code"].fillna("NONE"), post["is_night"]))
    print("\nCity mismatch (orders.city_norm != customers.city):")
    cd_c = clean_deliv.merge(customers.rename(columns={"city": "cust_city"}), on="customer_id", how="left")
    print((cd_c["city_norm"] != cd_c["cust_city"]).sum())

    print("\n=== 10. CHECK DUPLICATE TIMESTAMP SHIFT EFFECT ON NIGHT/POST-LAUNCH ===")
    # Check exact dup pairs where one is legacy_pos and one is app
    dup_diff_ts = dup_non_ref[dup_non_ref["order_id"].isin(ts_span[ts_span > 0].index)]
    print("Max diff in seconds for non-ref dup orders:", ts_span.max(), "Min >0:", ts_span[ts_span > 0].min())
    print("Distribution of duplicate order_ids by hour_ist shift:")
    app_ts = dup_diff_ts[dup_diff_ts["source_system"] == "app"].set_index("order_id")["ts_ist"]
    pos_ts = dup_diff_ts[dup_diff_ts["source_system"] == "legacy_pos"].set_index("order_id")["ts_ist"]
    both = pd.concat([app_ts.rename("app_ts"), pos_ts.rename("pos_ts")], axis=1).dropna()
    both["diff_sec"] = (both["pos_ts"] - both["app_ts"]).dt.total_seconds()
    print(f"Matched app+pos dup pairs: {len(both):,}")
    print(both["diff_sec"].describe().to_string())

    print("\n=== 11. CHECK NON-REFUND DUP ORDER_IDS WHERE REFUND EXISTS ===")
    print("Does any refunded base_order_id appear duplicated in orders?", ref["base_order_id"].isin(dup_non_ref["order_id"]).sum())

    print("\n=== 12. CHECK IF ANY `created_at` HAS NEGATIVE OR OUT-OF-RANGE VALUES / CITY MISSINGS ===")
    print("Null city_norm:", orders["city_norm"].isna().sum())
    print("Null gmv:", orders["gmv"].isna().sum())
    print("Null discount:", orders["discount"].isna().sum())
    print("Null delivery_fee:", orders["delivery_fee"].isna().sum())
    print("Null delivered_minutes among DELIVERED:", orders.loc[orders["status"] == "DELIVERED", "delivered_minutes"].isna().sum())
    print("Any discount > gmv?", (non_ref["discount"] > non_ref["gmv"]).sum())
    print("Orders with gmv <= 0 among non-refund:", (non_ref["gmv"] <= 0).sum())


if __name__ == "__main__":
    main()
