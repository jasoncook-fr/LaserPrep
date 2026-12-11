#!/usr/bin/env python3
"""Benchmark experimental composition models on controlled cutting tests.

The model predicts complete machine-cycle time for the controlled reference
geometry (20,000 mm, recorded speed, machine, JcT and point-count condition).
It is deliberately not a general SVG/job runtime estimator and is not wired
into production code.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from booking_estimator.machine_cycle_calibration import load_observations

REFERENCE_DISTANCE_MM = 20_000.0
DISTANCE_TOLERANCE_MM = 0.1
CORRECTED_FLAG = "user_confirmed_correction"


def fit_linear(x_values, y_values):
    """Fit y = intercept + slope*x; return None if x has no variation."""
    if len(x_values) < 2 or len(x_values) != len(y_values) or len(set(x_values)) < 2:
        return None
    n = len(x_values)
    x_mean = sum(x_values) / n
    y_mean = sum(y_values) / n
    ss_x = sum((x - x_mean) ** 2 for x in x_values)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, y_values)) / ss_x
    intercept = y_mean - slope * x_mean
    ss_total = sum((y - y_mean) ** 2 for y in y_values)
    ss_residual = sum(
        (y - (intercept + slope * x)) ** 2 for x, y in zip(x_values, y_values)
    )
    return {
        "intercept_line_cycle_s": intercept,
        "slope_s_per_spline_fraction": slope,
        "predicted_spline_cycle_s": intercept + slope,
        "r_squared": 1.0 - ss_residual / ss_total if ss_total else None,
        "fit_n": n,
    }


def _metrics(errors):
    if not errors:
        return {"n": 0, "mae_s": None, "rmse_s": None, "mean_error_s": None}
    return {
        "n": len(errors),
        "mae_s": sum(abs(value) for value in errors) / len(errors),
        "rmse_s": math.sqrt(sum(value * value for value in errors) / len(errors)),
        "mean_error_s": sum(errors) / len(errors),
    }


def _mean(values):
    return sum(values) / len(values) if values else None


def benchmark(records, speed_pct=100.0):
    """Benchmark constant and linear-composition models with grouped LOO CV."""
    measured = [row for row in records if row.get("duration_s") is not None]
    selected = []
    excluded = defaultdict(int)
    for row in measured:
        if not str(row.get("test_series", "")).startswith("same_distance_"):
            excluded["not_same_distance_series"] += 1
            continue
        if row.get("operation_type") != "vector_cut_test":
            excluded["not_vector_cut_test"] += 1
            continue
        if speed_pct is not None and row.get("nominal_speed_pct") != speed_pct:
            excluded["different_speed"] += 1
            continue
        distance = row.get("nominal_distance_mm")
        if distance is None or abs(float(distance) - REFERENCE_DISTANCE_MM) > DISTANCE_TOLERANCE_MM:
            excluded["not_reference_distance"] += 1
            continue
        if any(row.get(name) is None for name in (
            "machine_power_w", "jct", "nominal_speed_pct", "point_count",
            "segment_count", "line_fraction", "spline_fraction",
        )):
            excluded["missing_model_field"] += 1
            continue
        line_fraction = float(row["line_fraction"])
        spline_fraction = float(row["spline_fraction"])
        if (
            not 0.0 <= line_fraction <= 1.0
            or not 0.0 <= spline_fraction <= 1.0
            or abs(line_fraction + spline_fraction - 1.0) > 0.02
        ):
            excluded["invalid_composition"] += 1
            continue
        selected.append(row)

    groups = defaultdict(list)
    for row in selected:
        key = (
            row["machine_power_w"], row["jct"], row["nominal_speed_pct"],
            row["point_count"], row["segment_count"], row["nominal_distance_mm"],
        )
        groups[key].append(row)

    summary_rows = []
    prediction_rows = []
    for key, group in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        machine, jct, speed, points, segments, distance = key
        variants = [
            ("including_all_measured", list(group)),
            ("excluding_user_confirmed_correction", [
                row for row in group if row.get("quality_flag") != CORRECTED_FLAG
            ]),
        ]
        for variant, rows in variants:
            if len(rows) < 3:
                continue
            xs = [float(row["spline_fraction"]) for row in rows]
            ys = [float(row["duration_s"]) for row in rows]
            final_fit = fit_linear(xs, ys)
            baseline_errors = []
            linear_errors = []
            for index, held_out in enumerate(rows):
                train_x = xs[:index] + xs[index + 1:]
                train_y = ys[:index] + ys[index + 1:]
                baseline_prediction = _mean(train_y)
                fold_fit = fit_linear(train_x, train_y)
                linear_prediction = (
                    fold_fit["intercept_line_cycle_s"]
                    + fold_fit["slope_s_per_spline_fraction"] * xs[index]
                    if fold_fit else None
                )
                baseline_error = baseline_prediction - ys[index]
                linear_error = linear_prediction - ys[index] if linear_prediction is not None else None
                baseline_errors.append(baseline_error)
                if linear_error is not None:
                    linear_errors.append(linear_error)
                prediction_rows.append({
                    "machine_power_w": machine, "jct": jct, "nominal_speed_pct": speed,
                    "point_count": points, "segment_count": segments,
                    "nominal_distance_mm": distance, "fit_variant": variant,
                    "held_out_spline_fraction": xs[index],
                    "observed_cycle_s": ys[index],
                    "quality_flag": held_out.get("quality_flag", ""),
                    "constant_mean_prediction_s": baseline_prediction,
                    "constant_mean_error_s": baseline_error,
                    "linear_composition_prediction_s": linear_prediction,
                    "linear_composition_error_s": linear_error,
                })
            baseline_metrics = _metrics(baseline_errors)
            linear_metrics = _metrics(linear_errors)
            summary_rows.append({
                "machine_power_w": machine, "jct": jct, "nominal_speed_pct": speed,
                "point_count": points, "segment_count": segments,
                "nominal_distance_mm": distance, "fit_variant": variant,
                "n_observations": len(rows),
                "corrected_observations": sum(
                    row.get("quality_flag") == CORRECTED_FLAG for row in rows
                ),
                "mean_cycle_s": _mean(ys),
                "linear_intercept_line_cycle_s": (
                    final_fit["intercept_line_cycle_s"] if final_fit else None
                ),
                "linear_slope_s_per_spline_fraction": (
                    final_fit["slope_s_per_spline_fraction"] if final_fit else None
                ),
                "linear_predicted_spline_cycle_s": (
                    final_fit["predicted_spline_cycle_s"] if final_fit else None
                ),
                "linear_fit_r_squared": final_fit["r_squared"] if final_fit else None,
                "constant_loo_mae_s": baseline_metrics["mae_s"],
                "constant_loo_rmse_s": baseline_metrics["rmse_s"],
                "constant_loo_mean_error_s": baseline_metrics["mean_error_s"],
                "linear_loo_mae_s": linear_metrics["mae_s"],
                "linear_loo_rmse_s": linear_metrics["rmse_s"],
                "linear_loo_mean_error_s": linear_metrics["mean_error_s"],
                "linear_loo_mae_improvement_pct": (
                    (1.0 - linear_metrics["mae_s"] / baseline_metrics["mae_s"]) * 100.0
                    if baseline_metrics["mae_s"] not in (None, 0)
                    and linear_metrics["mae_s"] is not None else None
                ),
            })

    return {
        "measured_observations": len(measured),
        "selected_observations": len(selected),
        "excluded_counts": dict(sorted(excluded.items())),
        "group_count": len(groups),
        "summary_rows": summary_rows,
        "prediction_rows": prediction_rows,
    }


def write_csv(path, rows):
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _fmt(value, digits=1):
    return "n/a" if value is None else f"{value:.{digits}f}"


def write_report(output_dir, result, speed_pct):
    all_rows = [
        row for row in result["prediction_rows"]
        if row["fit_variant"] == "including_all_measured"
    ]
    baseline_errors = [row["constant_mean_error_s"] for row in all_rows]
    linear_errors = [
        row["linear_composition_error_s"] for row in all_rows
        if row["linear_composition_error_s"] is not None
    ]
    baseline = _metrics(baseline_errors)
    linear = _metrics(linear_errors)
    lines = [
        "# Experimental cutting composition model benchmark", "",
        "**Status: experimental only.** This benchmark does not modify or feed the production estimator.", "",
        "## Model scope", "",
        "- Operation: controlled same-distance vector cutting tests only.",
        "- Reference geometry distance: **20,000 mm**.",
        f"- Nominal speed filter: **{'all recorded speeds' if speed_pct is None else f'{speed_pct:g}%'}**.",
        "- Separate model group for each machine, JcT state, speed, point count and segment count.",
        "- Candidate A: predict the mean complete-cycle duration for the matching condition.",
        "- Candidate B: fit complete-cycle duration as a linear function of spline fraction within that condition.",
        "- Validation: leave-one-out cross-validation within each condition group.",
        "- Sensitivity: results are calculated both including and excluding the user-confirmed 1,625 s observation.",
        "",
        "The model predicts the complete machine cycle, not laser-on time. It is not a general runtime model: it does not yet predict arbitrary job lengths, materials, thicknesses, fills, travel distances or untested settings.",
        "",
        "## Dataset selection", "",
        f"- Measured observations in normalized dataset: **{result['measured_observations']}**",
        f"- Selected controlled cutting observations: **{result['selected_observations']}**",
        f"- Experimental condition groups: **{result['group_count']}**",
        f"- Groups with model summaries (including sensitivity variants): **{len(result['summary_rows'])}**",
        "",
        "Excluded measured observations:",
    ]
    if result["excluded_counts"]:
        lines.extend(f"- {name}: {count}" for name, count in result["excluded_counts"].items())
    else:
        lines.append("- None")
    lines += [
        "", "## Overall leave-one-out comparison (all selected controlled observations)", "",
        "| Candidate | n | MAE (s) | RMSE (s) | Mean error (s) |",
        "|---|---:|---:|---:|---:|",
        f"| Constant condition mean | {baseline['n']} | {_fmt(baseline['mae_s'])} | {_fmt(baseline['rmse_s'])} | {_fmt(baseline['mean_error_s'])} |",
        f"| Linear spline-composition fit | {linear['n']} | {_fmt(linear['mae_s'])} | {_fmt(linear['rmse_s'])} | {_fmt(linear['mean_error_s'])} |",
        "",
        "Positive mean error means overprediction; negative means underprediction. These cross-validation results describe interpolation among the five tested composition levels within a known condition, not generalization to new jobs or settings.",
        "",
        "## Condition-level fitted models and validation",
        "",
        "| Machine | JcT | Speed | Points | Variant | n | Line endpoint (s) | Spline endpoint (s) | LOO MAE (s) | Constant LOO MAE (s) | MAE change |",
        "|---:|:---:|---:|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in result["summary_rows"]:
        lines.append(
            f"| {row['machine_power_w']}W | {row['jct']} | {row['nominal_speed_pct']:g}% | "
            f"{row['point_count']} | {row['fit_variant']} | {row['n_observations']} | "
            f"{_fmt(row['linear_intercept_line_cycle_s'])} | "
            f"{_fmt(row['linear_predicted_spline_cycle_s'])} | "
            f"{_fmt(row['linear_loo_mae_s'])} | {_fmt(row['constant_loo_mae_s'])} | "
            f"{_fmt(row['linear_loo_mae_improvement_pct'])}% |"
        )
    lines += [
        "", "## Interpretation limits", "",
        "- The data contain only a small number of controlled composition levels per condition; leave-one-out errors are therefore sensitive to individual observations.",
        "- The 1,625 s corrected observation is retained in the primary model and separately excluded for sensitivity. It must not be silently discarded.",
        "- A linear composition fit is an empirical interpolation between tested line/spline mixtures. Do not extrapolate beyond spline fractions 0 to 1.",
        "- Point-count conditions are modeled separately; this benchmark does not establish a continuous point-count scaling law.",
        "- The 20,000 mm reference distance is fixed. No distance scaling is inferred.",
        "- Material/thickness details are not attached to every controlled test.",
        "- No production estimator coefficients or runtime pathways are changed.", "",
        "## Outputs", "",
        "- model_group_summary.csv: fitted condition-specific parameters and validation metrics.",
        "- leave_one_out_predictions.csv: individual held-out predictions and errors.",
        "- metrics.json: dataset selection and aggregate validation metrics.",
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "analysis_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    metrics = {
        "measured_observations": result["measured_observations"],
        "selected_observations": result["selected_observations"],
        "group_count": result["group_count"],
        "excluded_counts": result["excluded_counts"],
        "speed_filter_pct": speed_pct,
        "overall_constant_loo": baseline,
        "overall_linear_composition_loo": linear,
        "status": "experimental_only_not_connected_to_production",
    }
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")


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
    result = benchmark(records, speed_pct=speed)
    output_dir = args.output_dir or args.data_dir / "cutting_composition_model"
    write_csv(output_dir / "model_group_summary.csv", result["summary_rows"])
    write_csv(output_dir / "leave_one_out_predictions.csv", result["prediction_rows"])
    write_report(output_dir, result, speed)
    print(f"Analysis report: {output_dir / 'analysis_report.md'}")
    print(f"Selected observations: {result['selected_observations']}")
    print(f"Condition groups: {result['group_count']}")
    print(f"Model summaries: {len(result['summary_rows'])}")
    print(f"Leave-one-out predictions: {len(result['prediction_rows'])}")
    print("Production estimator unchanged.")


if __name__ == "__main__":
    main()
