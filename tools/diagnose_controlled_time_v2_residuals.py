#!/usr/bin/env python3
"""Diagnose held-out residuals from the time-v2 controlled Model C comparison.

Reads model_predictions.csv produced by compare_controlled_time_v2_models.py.
It does not refit models, alter observations, or modify production estimators.
Each validation scheme is summarized independently because each record appears
once in each scheme.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

DEFAULT_INPUT = Path(
    "data/cut_time_calibration/experimental_estimation/"
    "controlled_model_comparison_time_v2/model_predictions.csv"
)
DEFAULT_OUTPUT = Path(
    "data/cut_time_calibration/experimental_estimation/"
    "controlled_model_residual_diagnostics_time_v2"
)
TARGET_CONDITION = ("60W", "JcT OFF")
MODEL = "C_segment_plus_spline_condition"
DATASET = "primary_flagged_excluded"


def load_predictions(path: Path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        raw = list(csv.DictReader(handle))
    rows = []
    errors = []
    for source in raw:
        if source.get("model") != MODEL or source.get("dataset") != DATASET:
            continue
        try:
            row = {
                **source,
                "actual_s": float(source["actual_s"]),
                "predicted_s": float(source["predicted_s"]),
                "speed_percent": float(source["speed_percent"]),
                "segment_count": float(source["segment_count"]),
                "spline_fraction": float(source["spline_fraction"]),
            }
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"{source.get('record_id', '<unknown>')}: {exc}")
            continue
        row["residual_s"] = row["predicted_s"] - row["actual_s"]
        row["absolute_error_s"] = abs(row["residual_s"])
        row["absolute_percentage_error"] = (
            100.0 * row["absolute_error_s"] / row["actual_s"]
            if row["actual_s"] else None
        )
        rows.append(row)
    if not rows:
        raise ValueError(
            "No primary Model C predictions found. Check the input CSV and "
            "confirm it came from compare_controlled_time_v2_models.py."
        )
    return rows, errors


def summarize(rows):
    errors = [r["residual_s"] for r in rows]
    absolute = sorted(abs(e) for e in errors)
    n = len(rows)
    return {
        "n": n,
        "mae_s": sum(absolute) / n,
        "rmse_s": (sum(e * e for e in errors) / n) ** 0.5,
        "bias_s_predicted_minus_actual": sum(errors) / n,
        "median_absolute_error_s": (
            absolute[n // 2] if n % 2 else
            (absolute[n // 2 - 1] + absolute[n // 2]) / 2
        ),
        "max_absolute_error_s": max(absolute),
        "mean_absolute_percentage_error": sum(
            r["absolute_percentage_error"] for r in rows
            if r["absolute_percentage_error"] is not None
        ) / sum(r["absolute_percentage_error"] is not None for r in rows),
    }


def grouped(rows, field):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row[field]].append(row)
    result = []
    for key, items in sorted(buckets.items(), key=lambda pair: float(pair[0])):
        result.append({"factor": key, **summarize(items)})
    return result


def write_csv(path: Path, rows):
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(input_path: Path, output_dir: Path):
    rows, parse_errors = load_predictions(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    validation_summaries = []
    factor_summaries = []
    condition_summaries = []
    for validation in sorted({r["validation"] for r in rows}):
        validation_rows = [r for r in rows if r["validation"] == validation]
        validation_summaries.append({
            "validation": validation,
            **summarize(validation_rows),
        })
        for machine, jct in sorted({(r["machine"], r["jct"]) for r in validation_rows}):
            subset = [r for r in validation_rows
                      if (r["machine"], r["jct"]) == (machine, jct)]
            condition_summaries.append({
                "validation": validation,
                "machine": machine,
                "jct": jct,
                **summarize(subset),
            })

        for field in ("speed_percent", "spline_fraction", "segment_count"):
            for item in grouped(validation_rows, field):
                factor_summaries.append({
                    "validation": validation,
                    "factor_name": field,
                    **item,
                })

    target_rows = [
        r for r in rows
        if (r["machine"], r["jct"]) == TARGET_CONDITION
    ]
    target_summaries = []
    target_factor_summaries = []
    for validation in sorted({r["validation"] for r in target_rows}):
        subset = [r for r in target_rows if r["validation"] == validation]
        target_summaries.append({
            "validation": validation,
            **summarize(subset),
        })
        for field in ("speed_percent", "spline_fraction", "segment_count"):
            for item in grouped(subset, field):
                target_factor_summaries.append({
                    "validation": validation,
                    "factor_name": field,
                    **item,
                })

    top_errors = sorted(
        rows,
        key=lambda r: r["absolute_error_s"],
        reverse=True,
    )
    detail_fields = [
        "validation", "record_id", "machine", "jct", "speed_percent",
        "segment_count", "spline_fraction", "actual_s", "predicted_s",
        "residual_s", "absolute_error_s", "absolute_percentage_error",
        "held_out_group",
    ]
    largest = [{key: row.get(key) for key in detail_fields}
               for row in top_errors[:30]]

    write_csv(output_dir / "validation_summary.csv", validation_summaries)
    write_csv(output_dir / "condition_summary.csv", condition_summaries)
    write_csv(output_dir / "factor_summary_all_conditions.csv", factor_summaries)
    write_csv(output_dir / "target_60W_JcT_OFF_summary.csv", target_summaries)
    write_csv(output_dir / "target_60W_JcT_OFF_factors.csv", target_factor_summaries)
    write_csv(output_dir / "largest_residuals.csv", largest)

    report = [
        "# time-v2 Model C residual diagnostic",
        "",
        "Research-only diagnostic of existing held-out predictions. No model is",
        "refitted and no production estimator or coefficients are changed.",
        "",
        f"- Input: `{input_path}`",
        f"- Model: {MODEL}",
        f"- Dataset: {DATASET}",
        f"- Prediction rows: {len(rows)}",
        f"- Parse issues: {len(parse_errors)}",
        "- The same record can appear once in each validation scheme; results",
        "  are therefore summarized separately by validation method.",
        "",
        "## Overall validation results",
        "",
        "| Validation | n | MAE (s) | RMSE (s) | Bias (s) | MAPE |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for item in validation_summaries:
        report.append(
            f"| {item['validation']} | {item['n']} | {item['mae_s']:.1f} | "
            f"{item['rmse_s']:.1f} | {item['bias_s_predicted_minus_actual']:.1f} | "
            f"{item['mean_absolute_percentage_error']:.1f}% |"
        )
    report += [
        "",
        "## Focus condition: 60W / JcT OFF",
        "",
        "| Validation | n | MAE (s) | RMSE (s) | Bias (s) | MAPE |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for item in target_summaries:
        report.append(
            f"| {item['validation']} | {item['n']} | {item['mae_s']:.1f} | "
            f"{item['rmse_s']:.1f} | {item['bias_s_predicted_minus_actual']:.1f} | "
            f"{item['mean_absolute_percentage_error']:.1f}% |"
        )
    report += [
        "",
        "### Focus-condition breakdown",
        "",
        "| Validation | Factor | Value | n | MAE (s) | Bias (s) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for item in target_factor_summaries:
        report.append(
            f"| {item['validation']} | {item['factor_name']} | {item['factor']} | "
            f"{item['n']} | {item['mae_s']:.1f} | "
            f"{item['bias_s_predicted_minus_actual']:.1f} |"
        )
    report += [
        "",
        "## Largest absolute residuals",
        "",
        "| Validation | Record | Condition | Speed | Segments | Spline | Actual (s) | "
        "Predicted (s) | Residual (s) | Abs. error (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in largest[:20]:
        report.append(
            f"| {row['validation']} | {row['record_id']} | "
            f"{row['machine']} {row['jct']} | {row['speed_percent']:g}% | "
            f"{row['segment_count']:g} | {row['spline_fraction']:g} | "
            f"{row['actual_s']:.1f} | {row['predicted_s']:.1f} | "
            f"{row['residual_s']:.1f} | {row['absolute_error_s']:.1f} |"
        )
    report += [
        "",
        "## Interpretation limits",
        "",
        "- These are controlled tests at a fixed nominal path length, not",
        "  independent production SVG jobs.",
        "- Small factor groups should be treated as descriptive, not stable",
        "  estimates of general performance.",
        "- Residual patterns identify where this candidate struggles; they do",
        "  not establish the physical or controller-level cause.",
        "- The two flagged 907-second records are absent from primary predictions;",
        "  this diagnostic does not reassess their validity.",
        "- No coefficients are promoted and production remains unchanged.",
        "",
    ]
    if parse_errors:
        report += ["## Rows skipped", ""] + [f"- {e}" for e in parse_errors] + [""]
    (output_dir / "residual_diagnostic_report.md").write_text(
        "\n".join(report), encoding="utf-8"
    )
    metrics = {
        "model": MODEL,
        "dataset": DATASET,
        "prediction_rows": len(rows),
        "parse_errors": parse_errors,
        "overall": validation_summaries,
        "focus_condition": {
            "machine": TARGET_CONDITION[0],
            "jct": TARGET_CONDITION[1],
            "summaries": target_summaries,
            "factor_summaries": target_factor_summaries,
        },
        "status": "research_only_no_refit_no_production_changes",
    }
    (output_dir / "residual_diagnostic_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run(args.input, args.output_dir)
    print("TIME-V2 CONTROLLED MODEL C RESIDUAL DIAGNOSTIC")
    print(f"Prediction rows: {result['prediction_rows']}")
    print("Focus condition: 60W / JcT OFF")
    for item in result["focus_condition"]["summaries"]:
        print(
            f"  {item['validation']}: n={item['n']}, "
            f"MAE={item['mae_s']:.1f}s, RMSE={item['rmse_s']:.1f}s, "
            f"bias={item['bias_s_predicted_minus_actual']:.1f}s"
        )
    print(f"Outputs: {args.output_dir}")
    print("Research only; no refit and no production changes.")


if __name__ == "__main__":
    main()
