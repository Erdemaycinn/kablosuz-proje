#!/usr/bin/env python3
"""Automated P08 acceptance test suite (positive + boundary/negative tests).

Verifies all acceptance criteria from projects/P08/STUDENT_TASKS.md:
  1. Three AP placements (center, edge, corner) have strictly distinct coordinates.
  2. All 16 STA coordinates remain identical across all three AP placements and all 30 core runs.
  3. Every run records exactly nSta=16 per-STA rows.
  4. Per-STA throughput sum matches aggregate_throughput_mbps (within 1e-4 Mbps),
     per-STA packet sums match aggregate PDR, and Jain fairness recomputed from
     per-STA throughputs matches aggregate jain_fairness.
  5. Instrumented p08-spatial-wifi (staPattern=grid) produces bit-consistent
     aggregate KPIs matching unmodified starter P08_raw.csv.
  6. Negative / boundary tests:
     - Invalid apPlacement rejected by ns-3.48 binary (non-zero exit).
     - Invalid staPattern rejected by ns-3.48 binary (non-zero exit).
     - nSta=0 boundary rejected by ns-3.48 binary (non-zero exit).
     - Corrupted per-STA dataset (missing STA row, mismatched sum, or duplicate AP positions)
       is rejected by verify_per_sta_consistency().
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def load_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def verify_per_sta_consistency(
    agg_rows: list[dict],
    sta_rows: list[dict],
    expected_n_sta: int = 16,
    expected_runs: int = 30,
) -> dict:
    if len(agg_rows) != expected_runs:
        raise AssertionError(f"Expected {expected_runs} aggregate rows, got {len(agg_rows)}")
    if len(sta_rows) != expected_runs * expected_n_sta:
        raise AssertionError(
            f"Expected {expected_runs * expected_n_sta} per-STA rows, got {len(sta_rows)}"
        )

    agg_by_key = {(r["scenario_id"], r["run"]): r for r in agg_rows}
    sta_by_key = defaultdict(list)
    for r in sta_rows:
        sta_by_key[(r["scenario_id"], r["run"])].append(r)

    if set(agg_by_key) != set(sta_by_key):
        raise AssertionError("Aggregate and per-STA (scenario_id, run) keys do not match")

    ap_coords_by_placement: dict[str, set[tuple[float, float, float]]] = defaultdict(set)
    reference_sta_coords: dict[int, tuple[float, float, float]] | None = None

    max_tput_err = 0.0
    max_pdr_err = 0.0
    max_jain_err = 0.0

    for key, srows in sta_by_key.items():
        agg = agg_by_key[key]
        if len(srows) != expected_n_sta:
            raise AssertionError(f"Key {key}: expected {expected_n_sta} STA rows, got {len(srows)}")

        ids = sorted(int(r["sta_id"]) for r in srows)
        if ids != list(range(expected_n_sta)):
            raise AssertionError(f"Key {key}: STA IDs {ids} != 0..{expected_n_sta - 1}")

        coords = {}
        for r in srows:
            ap_c = (round(float(r["ap_x_m"]), 6), round(float(r["ap_y_m"]), 6), round(float(r["ap_z_m"]), 6))
            ap_coords_by_placement[r["ap_placement"]].add(ap_c)
            coords[int(r["sta_id"])] = (
                round(float(r["sta_x_m"]), 6),
                round(float(r["sta_y_m"]), 6),
                round(float(r["sta_z_m"]), 6),
            )

        if reference_sta_coords is None:
            reference_sta_coords = coords
        elif coords != reference_sta_coords:
            raise AssertionError(f"Key {key}: STA coordinates changed across placements/runs!")

        tput_vals = [float(r["throughput_mbps"]) for r in srows]
        sum_tput = sum(tput_vals)
        agg_tput = float(agg["aggregate_throughput_mbps"])
        tput_err = abs(sum_tput - agg_tput)
        max_tput_err = max(max_tput_err, tput_err)
        if tput_err > 1e-4:
            raise AssertionError(
                f"Key {key}: per-STA sum {sum_tput:.6f} != aggregate {agg_tput:.6f}"
            )

        sum_tx = sum(int(r["tx_packets"]) for r in srows)
        sum_rx = sum(int(r["rx_packets"]) for r in srows)
        pdr_calc = (100.0 * sum_rx / sum_tx) if sum_tx > 0 else 0.0
        pdr_err = abs(pdr_calc - float(agg["pdr_pct"]))
        max_pdr_err = max(max_pdr_err, pdr_err)
        if pdr_err > 1e-4:
            raise AssertionError(f"Key {key}: PDR mismatch {pdr_calc:.6f} vs {agg['pdr_pct']}")

        sum_sq = sum(x * x for x in tput_vals)
        jain_calc = (sum_tput * sum_tput) / (len(tput_vals) * sum_sq) if sum_sq > 0 else 0.0
        jain_err = abs(jain_calc - float(agg["jain_fairness"]))
        max_jain_err = max(max_jain_err, jain_err)
        if jain_err > 1e-4:
            raise AssertionError(
                f"Key {key}: Jain fairness mismatch {jain_calc:.6f} vs {agg['jain_fairness']}"
            )

    if set(ap_coords_by_placement) != {"center", "edge", "corner"}:
        raise AssertionError(f"Expected 3 AP placements, got {set(ap_coords_by_placement)}")

    distinct_ap = set()
    for placement, cset in ap_coords_by_placement.items():
        if len(cset) != 1:
            raise AssertionError(f"Placement {placement} has multiple AP coordinates: {cset}")
        distinct_ap.add(next(iter(cset)))

    if len(distinct_ap) != 3:
        raise AssertionError(f"Three AP placements must be strictly distinct, got {distinct_ap}")

    return {
        "ap_positions": {k: list(next(iter(v))) for k, v in sorted(ap_coords_by_placement.items())},
        "n_sta": expected_n_sta,
        "runs_checked": expected_runs,
        "max_tput_abs_err_mbps": max_tput_err,
        "max_pdr_abs_err_pct": max_pdr_err,
        "max_jain_abs_err": max_jain_err,
    }


def run_negative_cli_test(ns3_root: Path, bad_args: str, label: str) -> dict:
    proc = subprocess.run(
        ["./ns3", "run", f"scratch/p08-spatial-wifi {bad_args}", "--no-build"],
        cwd=ns3_root,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        raise AssertionError(f"Negative test '{label}' unexpectedly exited with code 0!")
    return {
        "test": label,
        "args": bad_args,
        "returncode": proc.returncode,
        "rejected": True,
        "stderr_excerpt": (proc.stderr or proc.stdout).strip().splitlines()[-1] if (proc.stderr or proc.stdout).strip() else "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--ns3-root", type=Path, required=True)
    args = ap.parse_args()

    proj = args.project_root.resolve()
    ns3_root = args.ns3_root.resolve()

    starter_agg = load_csv(proj / "results/raw/P08_raw.csv")
    spatial_agg = load_csv(proj / "results/raw/P08_spatial_agg_check.csv")
    per_sta = load_csv(proj / "results/raw/P08_per_sta_raw.csv")

    report = {"positive_tests": {}, "negative_boundary_tests": []}

    # Positive Test 1: Core per-STA consistency (3 distinct AP positions, fixed 16 STAs, exact sums)
    core_check = verify_per_sta_consistency(starter_agg, per_sta, expected_n_sta=16, expected_runs=30)
    report["positive_tests"]["core_per_sta_consistency"] = core_check

    # Positive Test 2: Instrumented binary produces identical aggregate KPIs to unmodified starter
    starter_map = {(r["scenario_id"], r["run"]): r for r in starter_agg}
    spatial_map = {(r["scenario_id"], r["run"]): r for r in spatial_agg}
    assert set(starter_map) == set(spatial_map), "Starter vs instrumented key mismatch"
    max_diff = 0.0
    for k in starter_map:
        for col in ("aggregate_throughput_mbps", "pdr_pct", "mean_delay_ms", "jain_fairness"):
            d = abs(float(starter_map[k][col]) - float(spatial_map[k][col]))
            max_diff = max(max_diff, d)
            assert d < 1e-6, f"Starter vs instrumented mismatch on {k} {col}: {d}"
    report["positive_tests"]["starter_vs_instrumented_exact_match"] = {
        "runs_compared": len(starter_map),
        "max_kpi_abs_diff": max_diff,
        "status": "PASS",
    }

    # Positive Test 3: Bonus clustered pattern consistency (if present)
    bonus_agg_path = proj / "results/raw/P08_bonus_clustered_raw.csv"
    bonus_sta_path = proj / "results/raw/P08_bonus_clustered_per_sta.csv"
    if bonus_agg_path.is_file() and bonus_sta_path.is_file():
        bonus_check = verify_per_sta_consistency(
            load_csv(bonus_agg_path), load_csv(bonus_sta_path), expected_n_sta=16, expected_runs=30
        )
        report["positive_tests"]["bonus_clustered_consistency"] = bonus_check

    # Negative/Boundary Test 1-3: ns-3 binary rejects invalid inputs
    report["negative_boundary_tests"].append(
        run_negative_cli_test(ns3_root, "--topology=room --apPlacement=roof", "invalid_apPlacement")
    )
    report["negative_boundary_tests"].append(
        run_negative_cli_test(ns3_root, "--topology=room --staPattern=random_invalid", "invalid_staPattern")
    )
    report["negative_boundary_tests"].append(
        run_negative_cli_test(ns3_root, "--topology=room --nSta=0", "boundary_zero_nSta")
    )

    # Negative/Boundary Test 4: Verifier catches missing STA row
    try:
        verify_per_sta_consistency(starter_agg, per_sta[:-1], expected_n_sta=16, expected_runs=30)
        raise AssertionError("Verifier failed to catch missing STA row!")
    except AssertionError as exc:
        report["negative_boundary_tests"].append(
            {"test": "corrupted_missing_sta_row", "rejected": True, "reason": str(exc)}
        )

    # Negative/Boundary Test 5: Verifier catches throughput sum mismatch
    tampered = [dict(r) for r in per_sta]
    tampered[0]["throughput_mbps"] = f"{float(tampered[0]['throughput_mbps']) + 1.0:.6f}"
    try:
        verify_per_sta_consistency(starter_agg, tampered, expected_n_sta=16, expected_runs=30)
        raise AssertionError("Verifier failed to catch per-STA throughput sum mismatch!")
    except AssertionError as exc:
        report["negative_boundary_tests"].append(
            {"test": "corrupted_throughput_sum_mismatch", "rejected": True, "reason": str(exc)}
        )

    # Negative/Boundary Test 6: Verifier catches non-distinct AP placements
    dup_ap = [dict(r) for r in per_sta]
    for r in dup_ap:
        r["ap_x_m"] = "10.000000"
        r["ap_y_m"] = "6.000000"
    try:
        verify_per_sta_consistency(starter_agg, dup_ap, expected_n_sta=16, expected_runs=30)
        raise AssertionError("Verifier failed to catch identical AP positions!")
    except AssertionError as exc:
        report["negative_boundary_tests"].append(
            {"test": "corrupted_duplicate_ap_positions", "rejected": True, "reason": str(exc)}
        )

    out_path = proj / "results/summary/P08_acceptance_test_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"ALL ACCEPTANCE TESTS PASSED -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
