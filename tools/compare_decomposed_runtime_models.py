#!/usr/bin/env python3
"""Compare additive cut/vector decomposition with the existing ridge baseline.

Research-only. Uses the same eligible jobs and validation folds for both models.
Reports errors by held-out machine condition. Does not select coefficients or
modify production estimation.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.empirical_runtime_candidate import (
    eligible_rows, fit_model as fit_baseline, predict as predict_baseline,
)
from booking_estimator.decomposed_runtime_candidate import (
    fit_model as fit_decomposed, predict as predict_decomposed,
    score_predictions, cross_validate,
)

ALPHA = 1.0


def _baseline_cross_validate(rows, method):
    if method == "leave_one_job_out":
        folds = [(rows[:i] + rows[i + 1:], [row])
                 for i, row in enumerate(rows)]
    elif method == "leave_one_condition_out":
        conditions = sorted({
            (row["machine"], row["jct_condition"]) for row in rows
        })
        folds = []
        for condition in conditions:
            held = [row for row in rows
                    if (row["machine"], row["jct_condition"]) == condition]
            training = [row for row in rows if row not in held]
            if held and len(training) >= 7:
                folds.append((training, held))
    else:
        raise ValueError(method)

    predictions = []
    for training, held_rows in folds:
        model = fit_baseline(training, alpha=ALPHA)
        for row in held_rows:
            predictions.append({
                "file": row.get("file", ""),
                "machine": row["machine"],
                "jct_condition": row["jct_condition"],
                "actual_s": float(row["actual_runtime_seconds"]),
                "predicted_s": predict_baseline(model, row),
            })
    return predictions


def _metrics(predictions):
    return score_predictions(predictions)


def _condition_metrics(predictions):
    groups = defaultdict(list)
    for item in predictions:
        groups[(item["machine"], item["jct_condition"])].append(item)
    result = []
    for (machine, condition), items in sorted(groups.items()):
        result.append({
            "machine": machine,
            "jct_condition": condition,
            **_metrics(items),
        })
    return result


def run(input_csv):
    with Path(input_csv).open(newline="", encoding="utf-8-sig") as handle:
        rows = eligible_rows(csv.DictReader(handle))
    if len(rows) < 7:
        raise ValueError(f"Only {len(rows)} eligible jobs; at least 7 are required.")

    results = []
    condition_results = []
    all_predictions = []
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        baseline_predictions = _baseline_cross_validate(rows, method)
        _, decomposed_predictions = cross_validate(
            rows, alpha=ALPHA, method=method
        )
        model_predictions = (
            ("existing_baseline", baseline_predictions),
            ("additive_cut_vector_condition", decomposed_predictions),
        )
        for model_name, predictions in model_predictions:
            results.append({
                "model": model_name,
                "validation": method,
                **_metrics(predictions),
            })
            for item in _condition_metrics(predictions):
                condition_results.append({
                    "model": model_name,
                    "validation": method,
                    **item,
                })
            for item in predictions:
                all_predictions.append({
                    "model": model_name,
                    "validation": method,
                    **item,
                })

    full_model = fit_decomposed(rows, alpha=ALPHA)
    return {
        "eligible_jobs": len(rows),
        "condition_counts": {
            f"{machine} {condition}": sum(
                row["machine"] == machine and row["jct_condition"] == condition
                for row in rows
            )
            for machine, condition in sorted({
                (row["machine"], row["jct_condition"]) for row in rows
            })
        },
        "alpha": ALPHA,
        "reference_condition": full_model["reference_condition"],
        "results": results,
        "condition_results": condition_results,
        "full_data_candidate_coefficients": full_model["interpretable_coefficients"],
        "interpretation_warning": full_model["interpretation_warning"],
        "predictions": all_predictions,
        "status": "experimental_comparison_only_no_model_selected",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=Path("data/machine_cycle_calibration/decomposition_comparison"))
    args = parser.parse_args()
    result = run(args.batch_summary_csv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "metrics.json").write_text(
        json.dumps({key: value for key, value in result.items()
                    if key != "predictions"}, indent=2) + "\n",
        encoding="utf-8",
    )
    prediction_fields = ["model", "validation", "file", "machine",
                         "jct_condition", "actual_s", "predicted_s"]
    with (args.output_dir / "cross_validation_predictions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=prediction_fields)
        writer.writeheader()
        writer.writerows(result["predictions"])

    condition_fields = [
        "model", "validation", "machine", "jct_condition", "n",
        "mae_s", "rmse_s", "mean_error_s", "median_absolute_error_s",
    ]
    with (args.output_dir / "condition_metrics.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=condition_fields)
        writer.writeheader()
        writer.writerows(result["condition_results"])

    print("ADDITIVE RUNTIME DECOMPOSITION COMPARISON")
    print(f"Eligible vector-only jobs: {result['eligible_jobs']}")
    print(f"Fixed ridge alpha: {ALPHA}")
    print(f"Reference condition: {result['reference_condition']}")
    print("\nModel / validation / n / MAE s / RMSE s / bias s")
    for item in result["results"]:
        print(f"{item['model']} / {item['validation']} / {item['n']} / "
              f"{item['mae_s']:.2f} / {item['rmse_s']:.2f} / "
              f"{item['mean_error_s']:.2f}")

    print("\nPer-condition validation errors")
    print("Model / validation / condition / n / MAE s / RMSE s / bias s")
    for item in result["condition_results"]:
        condition = f"{item['machine']} {item['jct_condition']}"
        print(f"{item['model']} / {item['validation']} / {condition} / "
              f"{item['n']} / {item['mae_s']:.2f} / {item['rmse_s']:.2f} / "
              f"{item['mean_error_s']:.2f}")

    print("\nCandidate full-data coefficients (descriptive only):")
    print(json.dumps(result["full_data_candidate_coefficients"], indent=2))
    print(f"\nOutputs: {args.output_dir}")
    print("No model selected; production estimator unchanged.")


if __name__ == "__main__":
    main()
