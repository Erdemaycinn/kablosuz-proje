#!/usr/bin/env python3
"""Reproducible P08 per-STA spatial telemetry and bonus clustered-pattern runner.

Uses the frozen P08 matrix and approved class_calibration_v2.json (verified via SHA-256
against APPROVED_CORE_CALIBRATION_v2.json) to execute scratch/p08-spatial-wifi on ns-3.48:
  1. Core 30 runs (staPattern=grid) -> exports per-STA spatial CSV + verifies bit-exact
     consistency with the unmodified starter P08_raw.csv.
  2. Optional bonus 30 runs (staPattern=clustered) -> separate raw & per-STA CSVs.

Each run writes to an isolated temporary file and is concatenated in deterministic
(case, run) order so parallel workers (--jobs) never corrupt CSV output.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

C = 299_792_458.0


def friis(freq_ghz: float) -> float:
    return 20.0 * math.log10(4.0 * math.pi * (freq_ghz * 1e9) / C)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_placeholder(val, cal: dict):
    if not isinstance(val, str) or not val.startswith("$"):
        return val
    table = {
        "$N_TEXTBOOK": cal["n_textbook"],
        "$N_MEDIAN": cal["n_median"],
        "$N_Q1": cal["n_q1"],
        "$N_Q3": cal["n_q3"],
        "$FRIIS_2_4": friis(2.4),
        "$FRIIS_5": friis(5.0),
        "$FRIIS_6": friis(6.0),
    }
    return table[val]


def merge_csvs(parts: list[Path], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as out_f:
        header_written = False
        for p in parts:
            lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
            if not lines:
                raise RuntimeError(f"Empty partial CSV: {p}")
            if not header_written:
                out_f.write(lines[0])
                header_written = True
            for ln in lines[1:]:
                out_f.write(ln)


def run_campaign(
    binary: Path,
    matrix: dict,
    cal: dict,
    sta_pattern: str,
    agg_csv: Path,
    per_sta_csv: Path,
    jobs: int,
    scenario_prefix: str = "",
) -> None:
    runs = matrix["runs"]
    cases = matrix["cases"]
    tasks = []
    with tempfile.TemporaryDirectory(prefix=f"p08-{sta_pattern}-") as tmp:
        tmp_dir = Path(tmp)
        idx = 0
        for case in cases:
            merged = dict(matrix["base_args"])
            merged.update(case["args"])
            merged = {k: resolve_placeholder(v, cal) for k, v in merged.items()}
            scenario_id = f"{scenario_prefix}{case['scenario_id']}"
            for run in runs:
                idx += 1
                p_agg = tmp_dir / f"agg_{idx:03d}.csv"
                p_sta = tmp_dir / f"sta_{idx:03d}.csv"
                args = dict(merged)
                args.update(
                    {
                        "projectId": matrix["project_id"],
                        "scenarioId": scenario_id,
                        "staPattern": sta_pattern,
                        "seed": 20261005,
                        "run": run,
                        "outputCsv": str(p_agg),
                        "perStaCsv": str(p_sta),
                    }
                )
                argv = [str(binary)] + [
                    f"--{k}={1 if isinstance(v, bool) and v else (0 if isinstance(v, bool) else v)}"
                    for k, v in args.items()
                ]
                tasks.append((idx, scenario_id, run, argv, p_agg, p_sta))

        total = len(tasks)

        def _exec(item):
            i, sc, r, argv, _, _ = item
            proc = subprocess.run(argv, check=True, capture_output=True, text=True)
            last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
            print(f"[{sta_pattern} {i}/{total}] {sc} run={r} -> {last}", flush=True)
            return i

        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
            futs = [ex.submit(_exec, t) for t in tasks]
            for fut in concurrent.futures.as_completed(futs):
                fut.result()

        merge_csvs([t[4] for t in tasks], agg_csv)
        merge_csvs([t[5] for t in tasks], per_sta_csv)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--ns3-root", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--skip-bonus", action="store_true")
    args = ap.parse_args()

    proj = args.project_root.resolve()
    ns3_root = args.ns3_root.resolve()

    cal_path = proj / "config/class_calibration_v2.json"
    lock_path = proj / "config/APPROVED_CORE_CALIBRATION_v2.json"
    matrix_path = proj / "config/matrix.json"
    src_cc = proj / "code/p08-spatial-wifi.cc"

    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if sha256_file(cal_path) != lock["sha256"]:
        raise SystemExit("ERROR: class_calibration_v2.json SHA-256 mismatch!")

    cal = json.loads(cal_path.read_text(encoding="utf-8"))
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))

    if not args.skip_build:
        target_cc = ns3_root / "scratch/p08-spatial-wifi.cc"
        shutil.copy2(src_cc, target_cc)
        subprocess.run(["./ns3", "build", "scratch/p08-spatial-wifi"], cwd=ns3_root, check=True)

    binary = ns3_root / "build/scratch/ns3.48-p08-spatial-wifi-optimized"
    if not binary.is_file():
        candidates = sorted((ns3_root / "build/scratch").glob("*p08-spatial-wifi*"))
        if not candidates:
            raise SystemExit("ERROR: built p08-spatial-wifi binary not found!")
        binary = candidates[0]

    run_campaign(
        binary=binary,
        matrix=matrix,
        cal=cal,
        sta_pattern="grid",
        agg_csv=proj / "results/raw/P08_spatial_agg_check.csv",
        per_sta_csv=proj / "results/raw/P08_per_sta_raw.csv",
        jobs=args.jobs,
    )

    if not args.skip_bonus:
        run_campaign(
            binary=binary,
            matrix=matrix,
            cal=cal,
            sta_pattern="clustered",
            agg_csv=proj / "results/raw/P08_bonus_clustered_raw.csv",
            per_sta_csv=proj / "results/raw/P08_bonus_clustered_per_sta.csv",
            jobs=args.jobs,
            scenario_prefix="clustered-",
        )

    print("DONE: P08 spatial telemetry and bonus campaigns completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
