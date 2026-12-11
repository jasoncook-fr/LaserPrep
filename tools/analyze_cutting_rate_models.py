#!/usr/bin/env python3
"""Compare legacy bad-distance rates with controlled same-distance tests.

All observations are complete machine-cycle durations. Seconds/mm values are
effective cycle-time ratios, not physical laser-on cutting speeds. Descriptive
analysis only: this script never changes estimator coefficients.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from booking_estimator.machine_cycle_calibration import load_observations


def fit_linear(x_values, y_values):
    """OLS fit y = intercept + slope*x; return None if x has no variation."""
    if len(x_values) < 2 or len(set(x_values)) < 2:
        return None
    n = len(x_values)
    x_mean = sum(x_values) / n
    y_mean = sum(y_values) / n
    ss_x = sum((x - x_mean) ** 2 for x in x_values)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, y_values)) / ss_x
    intercept = y_mean - slope * x_mean
    ss_total = sum((y - y_mean) ** 2 for y in y_values)
    ss_residual = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(x_values, y_values))
    return {
        "slope_s_per_spline_fraction": slope,
        "intercept_pure_line_cycle_s": intercept,
        "predicted_pure_spline_cycle_s": intercept + slope,
        "r_squared": 1.0 - ss_residual / ss_total if ss_total else None,
        "n": n,
    }


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        import csv
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fmt(value, digits=3):
    return "n/a" if value is None else f"{value:.{digits}f}"


def analyze(records, speed_pct=100.0):
    measured = [row for row in records if row.get("duration_s") is not None]
    same = [
        row for row in measured
        if str(row.get("test_series", "")).startswith("same_distance_")
        and row.get("operation_type") == "vector_cut_test"
        and (speed_pct is None or row.get("nominal_speed_pct") == speed_pct)
    ]
    bad = [
        row for row in measured
        if str(row.get("test_series", "")).startswith("bad_distance_")
        and row.get("operation_type") == "vector_cut_test"
        and row.get("nominal_speed_pct") == 100.0
        and row.get("point_count") == 800
    ]

    condition_groups = defaultdict(list)
    for row in same:
        key = (
            row.get("machine_power_w"), row.get("jct"), row.get("nominal_speed_pct"),
            row.get("point_count"), row.get("segment_count"),
            row.get("line_fraction"), row.get("spline_fraction"),
            row.get("nominal_distance_mm"),
        )
        condition_groups[key].append(row)

    condition_rows = []
    for key, group in sorted(condition_groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        machine, jct, speed, points, segments, line_fraction, spline_fraction, distance = key
        durations = [float(row["duration_s"]) for row in group]
        condition_rows.append({
            "machine_power_w": machine, "jct": jct, "nominal_speed_pct": speed,
            "point_count": points, "segment_count": segments,
            "line_fraction": line_fraction, "spline_fraction": spline_fraction,
            "nominal_distance_mm": distance, "n": len(durations),
            "mean_cycle_s": sum(durations) / len(durations),
            "median_cycle_s": median(durations),
            "min_cycle_s": min(durations), "max_cycle_s": max(durations),
            "mean_complete_cycle_s_per_m": (
                (sum(durations) / len(durations)) / (distance / 1000.0) if distance else None
            ),
            "contains_user_corrected_observation": any(
                row.get("quality_flag") == "user_confirmed_correction" for row in group
            ),
        })

    model_groups = defaultdict(list)
    for row in same:
        key = (
            row.get("machine_power_w"), row.get("jct"), row.get("nominal_speed_pct"),
            row.get("point_count"), row.get("segment_count"),
        )
        model_groups[key].append(row)

    model_rows = []
    for key, group in sorted(model_groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        machine, jct, speed, points, segments = key
        variants = [
            ("including_all_measured", group),
            ("excluding_user_confirmed_correction", [
                row for row in group if row.get("quality_flag") != "user_confirmed_correction"
            ]),
        ]
        for variant, selected in variants:
            usable = [row for row in selected if row.get("spline_fraction") is not None]
            fit = fit_linear(
                [float(row["spline_fraction"]) for row in usable],
                [float(row["duration_s"]) for row in usable],
            )
            if fit is None:
                continue
            model_rows.append({
                "machine_power_w": machine, "jct": jct, "nominal_speed_pct": speed,
                "point_count": points, "segment_count": segments,
                "fit_variant": variant, **fit,
                "timing_scope": "complete_machine_cycle",
                "interpretation": "descriptive composition fit at fixed nominal distance; intercept is not measured overhead",
            })

    matched = defaultdict(dict)
    for row in same:
        key = (
            row.get("machine_power_w"), row.get("jct"), row.get("nominal_speed_pct"),
            row.get("line_fraction"), row.get("spline_fraction"),
        )
        matched[key][row.get("point_count")] = row
    point_rows = []
    for key, pair in sorted(matched.items(), key=lambda item: tuple(str(v) for v in item[0])):
        if 800 not in pair or 1600 not in pair:
            continue
        low, high = pair[800], pair[1600]
        low_s, high_s = float(low["duration_s"]), float(high["duration_s"])
        point_rows.append({
            "machine_power_w": key[0], "jct": key[1], "nominal_speed_pct": key[2],
            "line_fraction": key[3], "spline_fraction": key[4],
            "duration_800pt_s": low_s, "duration_1600pt_s": high_s,
            "delta_1600_minus_800_s": high_s - low_s,
            "ratio_1600_over_800": high_s / low_s if low_s else None,
            "change_pct": (high_s / low_s - 1.0) * 100.0 if low_s else None,
            "800pt_quality_flag": low.get("quality_flag", ""),
            "1600pt_quality_flag": high.get("quality_flag", ""),
        })

    bad_groups = defaultdict(list)
    for row in bad:
        distance = row.get("nominal_distance_mm")
        if distance:
            bad_groups[(row.get("machine_power_w"), row.get("jct"))].append(
                float(row["duration_s"]) / float(distance)
            )

    same_groups = defaultdict(list)
    for row in same:
        distance = row.get("nominal_distance_mm")
        if distance:
            key = (
                row.get("machine_power_w"), row.get("jct"),
                row.get("nominal_speed_pct"), row.get("point_count"),
            )
            same_groups[key].append((float(row["duration_s"]) / float(distance), row))

    rate_rows = []
    for machine in sorted({row.get("machine_power_w") for row in same}):
        for jct in ("ON", "OFF"):
            legacy = bad_groups.get((machine, jct), [])
            legacy_mean = sum(legacy) / len(legacy) if legacy else None
            speeds = sorted({
                row.get("nominal_speed_pct") for row in same
                if row.get("machine_power_w") == machine and row.get("jct") == jct
            })
            for speed in speeds:
                for points in (800, 1600):
                    values = same_groups.get((machine, jct, speed, points), [])
                    if not values:
                        continue
                    rates = [item[0] for item in values]
                    line_rates = [rate for rate, row in values if row.get("line_fraction") == 1.0]
                    spline_rates = [rate for rate, row in values if row.get("spline_fraction") == 1.0]
                    mean_rate = sum(rates) / len(rates)
                    rate_rows.append({
                        "machine_power_w": machine, "jct": jct,
                        "nominal_speed_pct": speed, "point_count": points,
                        "n_compositions": len(rates),
                        "bad_distance_legacy_mean_s_per_mm_100pct": legacy_mean if speed == 100.0 else None,
                        "same_distance_mean_complete_cycle_s_per_mm": mean_rate,
                        "same_distance_pure_line_complete_cycle_s_per_mm": (
                            sum(line_rates) / len(line_rates) if line_rates else None
                        ),
                        "same_distance_pure_spline_complete_cycle_s_per_mm": (
                            sum(spline_rates) / len(spline_rates) if spline_rates else None
                        ),
                        "same_minus_legacy_pct": (
                            (mean_rate / legacy_mean - 1.0) * 100.0
                            if speed == 100.0 and legacy_mean else None
                        ),
                        "warning": "complete-cycle ratio, not physical laser-on rate; bad-distance source is confounded",
                    })

    return {
        "measured_observations": len(measured),
        "same_distance_selected": len(same),
        "bad_distance_100pct_800pt_selected": len(bad),
        "corrected_observations_in_same_distance": sum(
            row.get("quality_flag") == "user_confirmed_correction" for row in same
        ),
        "condition_rows": condition_rows, "model_rows": model_rows,
        "point_count_rows": point_rows, "rate_rows": rate_rows,
    }


def write_report(output_dir, result, speed_pct):
    lines = [
        "# Cutting-rate model comparison (experimental)", "",
        "This report compares the legacy bad-distance rate calculation with the controlled same-distance series. It is descriptive only and does not change estimator coefficients.", "",
        "## Timing interpretation", "",
        "All durations are **complete machine-cycle times**, including laser processing, head travel, machine movements and other overhead. Any seconds/mm value below is an effective complete-cycle ratio, **not** a physical laser-on cutting speed. The fitted intercept is not independently measured overhead.", "",
        "## Dataset selection", "",
        f"- Measured observations in normalized dataset: **{result['measured_observations']}**",
        f"- Selected same-distance cutting observations: **{result['same_distance_selected']}**",
        f"- Selected bad-distance 100% / 800-point observations: **{result['bad_distance_100pct_800pt_selected']}**",
        f"- User-corrected observations in selected same-distance data: **{result['corrected_observations_in_same_distance']}**",
        f"- Same-distance speed filter: **{'all available' if speed_pct is None else str(speed_pct) + '%'}**", "",
        "## Legacy versus controlled effective cycle-time ratios", "",
        "The legacy value reproduces the arithmetic mean of duration / reported distance for the 800-point, 100%-speed bad-distance series. Same-distance values use nominal 20,000 mm. These are not physical speeds: the durations include overhead and the bad-distance values are confounded.", "",
        "| Machine | JcT | Speed | Points | Bad-distance legacy s/mm | Same-distance mean s/mm | Pure-line s/mm | Pure-spline s/mm |",
        "|---:|:---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in result["rate_rows"]:
        lines.append(
            f"| {row['machine_power_w']}W | {row['jct']} | {row['nominal_speed_pct']:g}% | "
            f"{row['point_count']} | {fmt(row['bad_distance_legacy_mean_s_per_mm_100pct'], 5)} | "
            f"{fmt(row['same_distance_mean_complete_cycle_s_per_mm'], 5)} | "
            f"{fmt(row['same_distance_pure_line_complete_cycle_s_per_mm'], 5)} | "
            f"{fmt(row['same_distance_pure_spline_complete_cycle_s_per_mm'], 5)} |"
        )
    lines += [
        "", "## Composition fits", "",
        "For each machine/JcT/speed/point-count condition, OLS fits complete-cycle duration against spline fraction at fixed nominal distance. Fitted endpoints describe the observed composition trend; they do not identify independent additive line and spline speeds. Both versions show the influence of the user-confirmed 1,625 s correction.", "",
        "| Machine | JcT | Speed | Points | Variant | Pure-line fitted cycle s | Pure-spline fitted cycle s | Slope s/fraction | R² | n |",
        "|---:|:---:|---:|---:|---|---:|---:|---:|---:|---:|",
    ]
    for row in result["model_rows"]:
        lines.append(
            f"| {row['machine_power_w']}W | {row['jct']} | {row['nominal_speed_pct']:g}% | "
            f"{row['point_count']} | {row['fit_variant']} | "
            f"{fmt(row['intercept_pure_line_cycle_s'], 1)} | "
            f"{fmt(row['predicted_pure_spline_cycle_s'], 1)} | "
            f"{fmt(row['slope_s_per_spline_fraction'], 1)} | "
            f"{fmt(row['r_squared'], 4)} | {row['n']} |"
        )
    lines += [
        "", "## Matched 800-point versus 1,600-point comparisons", "",
        "Only matched machine/JcT/speed/composition pairs are included. A large ratio at one condition should be repeated before it is treated as a stable point-count effect.", "",
        "| Machine | JcT | Speed | Line fraction | 800pt s | 1600pt s | Change | Ratio |",
        "|---:|:---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in result["point_count_rows"]:
        lines.append(
            f"| {row['machine_power_w']}W | {row['jct']} | {row['nominal_speed_pct']:g}% | "
            f"{row['line_fraction']:.2f} | {row['duration_800pt_s']:.0f} | "
            f"{row['duration_1600pt_s']:.0f} | {row['change_pct']:+.1f}% | "
            f"{row['ratio_1600_over_800']:.2f}x |"
        )
    lines += [
        "", "## Interpretation limits", "",
        "- These are separate complete-machine-cycle experiments, not isolated laser-on measurements.",
        "- Same-distance tests hold nominal distance constant. They support composition comparisons but cannot independently identify additive line and spline physical speeds plus overhead.",
        "- The 1,625 s user-corrected observation is included in primary summaries and separately excluded in sensitivity fits. Do not silently discard or overwrite it.",
        "- The bad-distance series changes reported distance with spline fraction and is retained only to reproduce the legacy calculation, not as a preferred calibration source.",
        "- Material/thickness details are not attached to every controlled test.",
        "- No runtime estimator coefficients are changed by this analysis.", "",
        "## Outputs", "",
        "- condition_summary.csv: measured condition-level cycle-time summaries.",
        "- composition_models.csv: complete-cycle composition fits, with and without the corrected observation.",
        "- point_count_comparisons.csv: matched point-count comparisons.",
        "- rate_comparison.csv: legacy versus same-distance effective cycle-time ratios.",
        "- analysis_report.md: this report.",
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/machine_cycle_calibration"))
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--speed", choices=("100", "50", "all"), default="100")
    args = parser.parse_args()
    data_path = args.data_dir / "machine_cycle_observations.csv"
    if not data_path.exists():
        data_path = args.data_dir / "machine_cycle_observations.csv.gz"
    if not data_path.exists():
        parser.error(f"Could not find normalized observations in {args.data_dir}")
    speed = None if args.speed == "all" else float(args.speed)
    records = load_observations(data_path)
    result = analyze(records, speed_pct=speed)
    output_dir = args.output_dir or args.data_dir / "cutting_rate_analysis"
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "condition_summary.csv", result["condition_rows"])
    write_csv(output_dir / "composition_models.csv", result["model_rows"])
    write_csv(output_dir / "point_count_comparisons.csv", result["point_count_rows"])
    write_csv(output_dir / "rate_comparison.csv", result["rate_rows"])
    write_report(output_dir, result, speed)
    metrics = {
        key: result[key] for key in (
            "measured_observations", "same_distance_selected",
            "bad_distance_100pct_800pt_selected",
            "corrected_observations_in_same_distance",
        )
    }
    metrics["speed_filter_pct"] = speed
    metrics["output_files"] = [
        "condition_summary.csv", "composition_models.csv",
        "point_count_comparisons.csv", "rate_comparison.csv", "analysis_report.md",
    ]
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Analysis report: {output_dir / 'analysis_report.md'}")
    print(f"Condition summaries: {len(result['condition_rows'])}")
    print(f"Composition fits: {len(result['model_rows'])}")
    print(f"Matched point-count comparisons: {len(result['point_count_rows'])}")
    print(f"Rate comparisons: {len(result['rate_rows'])}")
    print("No estimator coefficients were changed.")


if __name__ == "__main__":
    main()
