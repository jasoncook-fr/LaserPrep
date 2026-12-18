#!/usr/bin/env python3
"""Audit machine-cycle observations for cross-speed matches and data gaps."""
from __future__ import annotations
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.machine_cycle_audit import (
    composition_outliers, coverage_rows, cross_speed_pairs, exact_cross_speed_matches,
)
from booking_estimator.machine_cycle_calibration import load_dataset

def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/machine_cycle_calibration")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    output = args.output_dir or args.data_dir / "audit"
    dataset = load_dataset(args.data_dir)
    observations = dataset["observations"]
    missing = dataset["missing_conditions"]
    measured = [r for r in observations if r.get("duration_s") is not None
                and not str(r.get("test_series", "")).startswith("bad_distance")]

    pairs = cross_speed_pairs(measured)
    exact = exact_cross_speed_matches(pairs)
    outliers = composition_outliers(measured)
    coverage = coverage_rows(measured, missing)

    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "cross_speed_comparisons.csv", pairs)
    write_csv(output / "exact_cross_speed_matches.csv", exact)
    write_csv(output / "composition_outlier_screen.csv", outliers)
    write_csv(output / "condition_coverage.csv", coverage)
    write_csv(output / "missing_conditions.csv", missing)

    vector_pairs = [r for r in pairs if r["operation_type"] == "vector_cut_test"]
    equal_vector_pairs = [r for r in exact if r["operation_type"] == "vector_cut_test"]
    lines = [
        "# Machine-cycle data consistency audit", "",
        "**Read-only diagnostic. No observations are changed, excluded from source data, or used to update estimator coefficients.**", "",
        "## Scope", "",
        f"- Dataset status: **{dataset['manifest']['dataset_status']}**",
        f"- Measured observations loaded: **{len(observations)}**",
        f"- Unfilled conditions: **{len(missing)}**",
        f"- Measured non-bad-distance records screened: **{len(measured)}**",
        "- The confounded bad-distance series is excluded from comparisons and coverage summaries; its source rows remain in missing_conditions.csv.",
        "- Cross-speed comparisons match the recorded condition fields (including fill area and scan direction) except nominal speed.",
        "- Composition outliers are screened across different line/spline compositions within the same machine/JcT/speed/point-count setup. They are not repeat-run outlier tests.", "",
        "## Cross-speed comparisons", "",
        f"- Matched pairs across all operation types: **{len(pairs)}**",
        f"- Matched vector-cut pairs: **{len(vector_pairs)}**",
        f"- Exact same-duration vector pairs: **{len(equal_vector_pairs)}**", "",
        "See cross_speed_comparisons.csv for every matched pair and exact_cross_speed_matches.csv for exact duration matches. A match is a review flag, not proof of duplicated data.", "",
        "## Composition outlier screen", "",
        f"- Flagged vector observations: **{len(outliers)}**", "",
        "The robust-z screen uses the median and median absolute deviation across line/spline compositions for each otherwise matched setup. It requires at least four compositions and a non-zero MAD. It is a prioritization aid only; geometry composition may genuinely affect cycle time.", "",
    ]
    if outliers:
        lines += ["| Source | Setup | Composition | Duration (s) | Group median (s) | Robust z |",
                  "|---|---|---:|---:|---:|---:|"]
        for r in outliers:
            setup = f"{r['machine_power_w']}W / JcT {r['jct']} / {r['nominal_speed_pct']}% / {r['point_count']} points"
            composition = f"{r['line_fraction']:.2f}/{r['spline_fraction']:.2f}"
            lines.append(f"| {r['source']} | {setup} | {composition} | {r['duration_s']:.1f} | {r['group_median_s']:.1f} | {r['robust_z']:.2f} |")
    else:
        lines.append("No observations met the screening threshold.")
    lines += [
        "", "## Missing experimental conditions", "",
        f"- Missing condition rows retained: **{len(missing)}**",
        "- missing_conditions.csv preserves every unfilled source condition.",
        "- condition_coverage.csv groups measured and missing composition slots by machine, JcT, nominal speed and point-count setup.", "",
        "## Interpretation rules", "",
        "1. Exact duration matches are not automatically classified as duplicates.",
        "2. No missing condition is treated as a zero-second observation.",
        "3. No observation is automatically removed, corrected or down-weighted.",
        (
            "4. The N4 correction is documented in the archived mixed-power source revision; N4 is a 100W observation and is not part of this 60W-only dataset."
            if dataset["manifest"].get("dataset_status") == "provisional_60w_only"
            else "4. The user-confirmed N4 correction remains intact and retains its source and quality flag.",
        ),
        "5. Repeated measurements of identical conditions are needed to estimate measurement variability; this screen cannot substitute for them.", "",
    ]
    report = output / "audit_report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print(f"Audit report: {report}")
    for name in ("cross_speed_comparisons.csv", "exact_cross_speed_matches.csv",
                 "composition_outlier_screen.csv", "condition_coverage.csv", "missing_conditions.csv"):
        print(f"Output: {output / name}")

if __name__ == "__main__":
    main()
