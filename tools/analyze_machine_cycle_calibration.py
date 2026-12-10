#!/usr/bin/env python3
"""Generate descriptive reports for the provisional machine-cycle dataset."""
from __future__ import annotations

import argparse
import csv
import gzip
import sys
from pathlib import Path

# When invoked as `python tools/analyze_machine_cycle_calibration.py`,
# Python places tools/ (rather than the repository root) on sys.path.
# Add the project root so the sibling booking_estimator package is importable.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from booking_estimator.machine_cycle_calibration import (
    fit_fill_cycle_models,
    load_observations,
    load_speed_profiles,
    summarize_observations,
)


def _dataset_path(data_dir, stem):
    plain = data_dir / f"{stem}.csv"
    compressed = data_dir / f"{stem}.csv.gz"
    return plain if plain.exists() else compressed


def _open_csv(path):
    opener = gzip.open if path.suffix == ".gz" else open
    return opener(path, "rt", newline="", encoding="utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/machine_cycle_calibration"))
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    output_dir = args.output_dir or args.data_dir / "analysis"
    output_dir.mkdir(parents=True, exist_ok=True)

    observations = load_observations(_dataset_path(args.data_dir, "machine_cycle_observations"))
    profiles = load_speed_profiles(_dataset_path(args.data_dir, "material_color_speed_profiles"))
    with _open_csv(_dataset_path(args.data_dir, "missing_conditions")) as handle:
        missing = list(csv.DictReader(handle))

    summaries = summarize_observations(observations)
    if summaries:
        with (output_dir / "condition_summary.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
            writer.writeheader()
            writer.writerows(summaries)

    fits = fit_fill_cycle_models(observations)
    corrections = [
        row for row in observations
        if row.get("quality_flag") == "user_confirmed_correction"
    ]
    profile_units = sorted({
        str(row.get("profile_speed_unit", "")).strip()
        for row in profiles if row.get("profile_speed_unit")
    })
    lines = [
        "# Machine-cycle calibration analysis (provisional)", "",
        "All durations in this dataset are **complete machine-cycle times**. They include laser processing, head travel, machine movements and other overhead. They are not laser-on times.", "",
        "## Dataset inventory", "",
        f"- Measured machine-cycle observations: **{len(observations)}**",
        f"- Unfilled test conditions: **{len(missing)}** (kept separate; never treated as zero)",
        f"- Material/colour profile entries: **{len(profiles)}**",
        f"- Material/colour profile speed units: **{', '.join(profile_units) if profile_units else 'not specified'}**",
    ]
    if corrections:
        lines += ["", "## User-confirmed data corrections", ""]
        for row in corrections:
            lines.append(
                f"- {row.get('source_sheet')}!{row.get('source_cell')}: "
                f"**{row.get('duration_s'):.0f} s** (corrected from the source workbook's erroneous entry)."
            )
    lines += [
        "", "## Filled engraving: descriptive cycle-time fits", "",
        "OLS: complete-cycle seconds = slope × fill area (mm²) + intercept. These fits are descriptive only; three areas per condition do not establish robust extrapolation.", "",
        "| Machine | Speed | Scan direction | s/mm² | Intercept (s) | R² | n |",
        "|---:|---:|---|---:|---:|---:|---:|",
    ]
    for fit in fits:
        r2 = "n/a" if fit["r_squared"] is None else f'{fit["r_squared"]:.5f}'
        lines.append(
            f'| {fit["machine_power_w"]:.0f}W | {fit["nominal_speed_pct"]:.0f}% | '
            f'{fit["scan_direction"]} | {fit["slope_s_per_mm2"]:.6f} | '
            f'{fit["intercept_s"]:.2f} | {r2} | {fit["n"]} |'
        )
    lines += [
        "", "## Interpretation limits", "",
        "- The fit slopes are effective complete-cycle area coefficients, not laser engraving speeds.",
        "- Intercepts are fitted cycle-time offsets; they are not independently measured overhead values.",
        "- The bad-distance series is retained with a bad_distance prefix but excluded from default summaries because reported distance changes with spline fraction.",
        "- Material/colour profile speed values are percentages, as confirmed by the experimenter; they are not physical speeds in mm/s.",
        "- The workbook does not identify a material/thickness for each controlled test, nor does the fill section specify JcT. These remain unknown.",
        "- These component tests are separate complete cycles. Their times must not simply be summed to estimate a combined job, because cycle overhead may be counted multiple times and interactions are not characterized.",
        "- No coefficients are written into the production estimator. This is a calibration and analysis layer only.", "",
        "## Next data-quality checks", "",
        "1. Confirm material/thickness and full profile details for the controlled tests.",
        "2. Add repeat runs for selected conditions to quantify measurement variability, prioritizing the 100W / 100% / JcT ON / 1,600-point pure-line condition (1625 s).",
        "3. Investigate point-count effects only after repeating the matched 800-point and 1,600-point conditions.",
        "4. Re-import the workbook when remaining conditions are filled; preserve the original source workbook.", "",
    ]
    report_path = output_dir / "analysis_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report: {report_path}")
    print(f"Condition summary: {output_dir / 'condition_summary.csv'}")


if __name__ == "__main__":
    main()
