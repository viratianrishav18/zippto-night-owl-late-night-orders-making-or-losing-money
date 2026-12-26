"""Statistical and integrity tests for the free-delivery experiment."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP_JSON = ROOT / "reports" / "experiment_results.json"


def test_experiment_integrity_and_itt_denominator():
    res = json.loads(EXP_JSON.read_text(encoding="utf-8"))
    integ = res["integrity"]
    assert integ["total_assignments"] == 42000
    assert integ["distinct_assigned_users"] == 42000
    assert integ["customers_missing_assignment"] == 0
    assert integ["treat_night_fee_violations"] == 0
    assert integ["ctrl_night_fee_violations"] == 0
    assert integ["day_fee_violations"] == 0
    assert res["srm"]["n_treat"] + res["srm"]["n_control"] == 42000
    assert res["srm"]["passed"] is True


def test_primary_lift_formula_consistency():
    res = json.loads(EXP_JSON.read_text(encoding="utf-8"))
    p = res["primary_outcome"]
    expected_lift = (p["mean_treat"] / p["mean_control"] - 1.0) * 100.0
    assert abs(expected_lift - p["lift_pct"]) < 0.1
    assert p["boot_ci_95_low"] < p["diff"] < p["boot_ci_95_high"]


def test_weekly_novelty_completeness():
    res = json.loads(EXP_JSON.read_text(encoding="utf-8"))
    weeks = res["weekly_effects"]
    assert len(weeks) == 8
    assert [w["calendar_week"] for w in weeks] == list(range(9, 17))
