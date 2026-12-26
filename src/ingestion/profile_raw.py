"""Comprehensive profiling script for Zippto Night Owl raw dataset."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "extracted"
OUT_JSON = Path(__file__).resolve().parents[2] / "data" / "staging" / "raw_profile.json"


def profile_dataframe(name: str, df: pd.DataFrame) -> dict:
    info: dict = {
        "name": name,
        "rows": int(len(df)),
        "cols": int(df.shape[1]),
        "columns": list(df.columns),
        "dtypes": {c: str(t) for c, t in df.dtypes.items()},
        "null_counts": {c: int(df[c].isna().sum()) for c in df.columns},
        "nunique": {c: int(df[c].nunique(dropna=True)) for c in df.columns},
        "exact_duplicate_rows": int(df.duplicated().sum()),
        "sample_rows": df.head(5).astype(str).to_dict(orient="records"),
    }
    return info


def main() -> None:
    orders = pd.read_csv(RAW_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(RAW_DIR / "customers.csv", low_memory=False)
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv", low_memory=False)
    stores = pd.read_csv(RAW_DIR / "stores.csv", low_memory=False)
    riders = pd.read_csv(RAW_DIR / "riders.csv", low_memory=False)
    rider_cost = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    with open(RAW_DIR / "cost_sheet.json", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    report: dict = {
        "tables": {
            "orders": profile_dataframe("orders", orders),
            "customers": profile_dataframe("customers", customers),
            "experiment_assignment": profile_dataframe("experiment_assignment", exp),
            "stores": profile_dataframe("stores", stores),
            "riders": profile_dataframe("riders", riders),
            "cost_rider_by_hour": profile_dataframe("cost_rider_by_hour", rider_cost),
        },
        "cost_sheet": cost_sheet,
    }

    # Detailed orders investigation
    print("=== ORDERS COLUMNS & SAMPLE ===")
    print(orders.columns.tolist())
    print(orders.dtypes)
    print(f"Total raw rows: {len(orders):,}")
    print(orders.head(8).to_string())

    print("\n=== ORDERS STATUS COUNTS ===")
    print(orders["status"].value_counts(dropna=False).to_string())

    print("\n=== ORDERS SOURCE_SYSTEM COUNTS ===")
    if "source_system" in orders.columns:
        print(orders["source_system"].value_counts(dropna=False).to_string())

    print("\n=== ORDERS CITY RAW VALUES ===")
    print(orders["city"].value_counts(dropna=False).to_string())

    print("\n=== ORDERS EXACT DUPLICATE ROWS ===")
    print(f"Exact duplicate rows: {orders.duplicated().sum():,}")
    print(f"Duplicate order_id rows (all rows): {orders.duplicated(subset=['order_id'], keep=False).sum():,}")

    # Check duplicates by status
    for st, grp in orders.groupby("status", dropna=False):
        dup_exact = grp.duplicated().sum()
        dup_id = grp.duplicated(subset=["order_id"]).sum()
        print(f"  status={st!r}: rows={len(grp):,}, exact_dups={dup_exact:,}, dup_order_id={dup_id:,}")

    # Check order_id overlap between statuses
    print("\n=== REFUNDED ORDER_ID ANALYSIS ===")
    ref = orders[orders["status"] == "REFUNDED"]
    non_ref = orders[orders["status"] != "REFUNDED"]
    print(f"Refund rows: {len(ref):,}, unique refund order_ids: {ref['order_id'].nunique():,}")
    print(f"Refund order_ids present in non-refund orders: {ref['order_id'].isin(non_ref['order_id']).sum():,}")
    if len(ref) > 0:
        print("Sample refund rows:")
        print(ref.head(5).to_string())
        matching = non_ref[non_ref["order_id"].isin(ref["order_id"].head(3))]
        print("Matching original orders:")
        print(matching.to_string())

    # Check non-refund duplicate order_ids
    non_ref_dup = non_ref[non_ref.duplicated(subset=["order_id"], keep=False)].sort_values("order_id")
    print(f"\n=== NON-REFUND DUPLICATE ORDER_IDs: {len(non_ref_dup):,} rows across {non_ref_dup['order_id'].nunique():,} order_ids ===")
    if len(non_ref_dup) > 0:
        print(non_ref_dup.head(10).to_string())
        # Check whether duplicate order_ids differ in any column
        diff_cols = []
        for col in non_ref.columns:
            n_diff = non_ref_dup.groupby("order_id")[col].nunique(dropna=False).gt(1).sum()
            if n_diff > 0:
                diff_cols.append((col, int(n_diff)))
        print("Columns differing across non-refund duplicate order_ids:", diff_cols)

    # Check numeric columns summary by status
    print("\n=== NUMERIC SUMMARY BY STATUS ===")
    num_cols = orders.select_dtypes(include="number").columns.tolist()
    for col in num_cols:
        print(f"Column: {col}")
        print(orders.groupby("status")[col].agg(["count", "min", "median", "mean", "max"]).to_string())

    # Check promo codes / discounts
    for col in orders.columns:
        if "promo" in col.lower() or "disc" in col.lower() or "test" in col.lower() or "flag" in col.lower():
            print(f"\n=== VALUE COUNTS FOR {col} (top 25) ===")
            print(orders[col].value_counts(dropna=False).head(25).to_string())

    # Check timestamp formats & source_system
    ts_cols = [c for c in orders.columns if "time" in c.lower() or "ts" in c.lower() or "date" in c.lower() or "created" in c.lower() or "at" in c.lower()]
    print(f"\n=== TIMESTAMP-LIKE COLS: {ts_cols} ===")
    for col in ts_cols:
        print(f"Sample {col} by source_system:")
        if "source_system" in orders.columns:
            for sys_val, g in orders.groupby("source_system", dropna=False):
                print(f"  [{sys_val}] (n={len(g):,}): {g[col].dropna().head(5).tolist()}")
                # Check timezone suffixes
                s = g[col].dropna().astype(str)
                has_z = s.str.endswith("Z").sum()
                has_plus = s.str.contains(r"\+05:?30|\+00:?00", regex=True).sum()
                print(f"    ends_with_Z={has_z:,}, has_offset={has_plus:,}, min={s.min()}, max={s.max()}")

    # Check customers & experiment_assignment & referential integrity
    print("\n=== CUSTOMERS ===")
    print(customers.shape, customers.columns.tolist())
    print(customers.head(5).to_string())
    print("Customers city counts:")
    if "city" in customers.columns:
        print(customers["city"].value_counts(dropna=False).to_string())
    for c in customers.columns:
        if customers[c].nunique(dropna=False) <= 20:
            print(f"  customers.{c}: {customers[c].value_counts(dropna=False).to_dict()}")
    print(f"Exact dup customer rows: {customers.duplicated().sum():,}, dup customer_id: {customers.duplicated(subset=['customer_id']).sum():,}")

    print("\n=== EXPERIMENT ASSIGNMENT ===")
    print(exp.shape, exp.columns.tolist())
    print(exp.head(5).to_string())
    for c in exp.columns:
        if exp[c].nunique(dropna=False) <= 20:
            print(f"  exp.{c}: {exp[c].value_counts(dropna=False).to_dict()}")
    print(f"Exact dup exp rows: {exp.duplicated().sum():,}, dup customer_id: {exp.duplicated(subset=['customer_id']).sum():,}")
    print(f"Exp customers not in customers.csv: {(~exp['customer_id'].isin(customers['customer_id'])).sum():,}")
    print(f"Customers not in exp: {(~customers['customer_id'].isin(exp['customer_id'])).sum():,}")

    print("\n=== REFERENTIAL INTEGRITY ===")
    print(f"orders.customer_id not in customers: {(~orders['customer_id'].isin(customers['customer_id'])).sum():,}")
    print(f"orders.store_id not in stores: {(~orders['store_id'].isin(stores['store_id'])).sum():,}")
    print(f"orders.rider_id not in riders (non-null): {(~orders['rider_id'].dropna().isin(riders['rider_id'])).sum():,}")
    print(f"orders.customer_id not in exp: {(~orders['customer_id'].isin(exp['customer_id'])).sum():,}")
    print(f"orders.customer_id unique: {orders['customer_id'].nunique():,}")
    print(f"orders with missing customer_id in customers (sample): {orders.loc[~orders['customer_id'].isin(customers['customer_id']), 'customer_id'].value_counts().head(10).to_dict()}")
    print(f"orders with invalid store_id (sample): {orders.loc[~orders['store_id'].isin(stores['store_id']), 'store_id'].value_counts().head(10).to_dict()}")

    # Check suspicious customer IDs / store IDs / rider IDs / promo codes / test patterns
    for col in ["customer_id", "store_id", "rider_id", "order_id"]:
        if col in orders.columns:
            s = orders[col].dropna().astype(str)
            test_hits = s[s.str.contains("TEST|DEMO|QA|DUMMY|FAKE|BOT|ADMIN|INTERNAL", case=False, regex=True)]
            if len(test_hits) > 0:
                print(f"\nTEST pattern hits in orders.{col}: {len(test_hits):,} rows; top values: {test_hits.value_counts().head(10).to_dict()}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\nSaved raw profile summary to {OUT_JSON}")


if __name__ == "__main__":
    main()
