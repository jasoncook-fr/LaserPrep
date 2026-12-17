#!/usr/bin/env python3
"""Evaluate isolated runtime v2 candidates with geometry-grouped validation.

Research only. Does not modify the production estimator or source data.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.runtime_v2_candidate import (
    ALPHA,
    fit_model,
    predict,
)

MODEL_NAMES = ("distance", "geometry", "condition")
ANOMALY_DEFAULT = "49m30s_100W_CB-1mm_OPT_ON.svg"


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def number(row, key):
    try:
        value = float(row[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric field {key!r}: {row.get(key)!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"Non-finite {key}: {value}")
    return value

def optional_number(row, key):
    """Return None for a blank optional measurement; reject malformed values."""
    raw = row.get(key)
    if raw is None or str(raw).strip() == "":
        return None
    return number(row, key)


def format_metric(value):
    return "n/a" if value is None else f"{value:.1f}"


def load_cohort(batch_path, audit_path, anomaly_file):
    batch_rows = read_csv(batch_path)
    audit_rows = read_csv(audit_path)

    batch_by_file = {row["file"]: row for row in batch_rows}
    eligible_audit = [
        row for row in audit_rows
        if row["v2_condition_eligible"].strip().lower() == "true"
    ]

    merged = []
    for audit in eligible_audit:
        filename = audit["file"]
        if filename not in batch_by_file:
            raise ValueError(f"Audit row missing from batch summary: {filename}")

        row = dict(batch_by_file[filename])
        row.update({
            "geometry_group": audit["geometry_group"],
            "geometry_group_source": audit["geometry_group_source"],
            "jct_condition_resolved": audit["jct_condition_resolved"],
            "optim_vectors_resolved": audit["optim_vectors_resolved"],
        })

        # Ensure the two sources agree on the measured geometry and runtime.
        for key in (
            "actual_runtime_seconds",
            "cut_length_mm",
            "vector_length_mm",
            "total_segment_count",
        ):
            if abs(number(row, key) - number(audit, key)) > 1e-6:
                raise ValueError(
                    f"Batch/audit mismatch for {filename}, field {key}"
                )

        merged.append(row)

    anomaly_rows = [
        row for row in merged if row["file"] == anomaly_file
    ]
    if len(anomaly_rows) != 1:
        raise ValueError(
            f"Expected exactly one eligible anomaly {anomaly_file!r}; "
            f"found {len(anomaly_rows)}"
        )

    training = [
        row for row in merged if row["file"] != anomaly_file
    ]

    if len(merged) != 17 or len(training) != 16:
        raise ValueError(
            "Expected 17 eligible rows and 16 non-anomalous rows; "
            f"found {len(merged)} and {len(training)}"
        )

    groups = defaultdict(list)
    for row in training:
        groups[row["geometry_group"]].append(row)

    repeated = {
        group: rows for group, rows in groups.items()
        if len(rows) > 1
    }
    if len(repeated) != 1 or sorted(
        len(rows) for rows in repeated.values()
    ) != [2]:
        raise ValueError(
            "Expected exactly one repeated geometry group of two "
            f"among the 16 training rows; found "
            f"{ {key: len(value) for key, value in repeated.items()} }"
        )

    return training, anomaly_rows[0], merged, groups


def metrics(predictions):
    if not predictions:
        return {"n": 0, "mae_s": None, "rmse_s": None, "bias_s": None}

    errors = [
        float(row["predicted_s"]) - float(row["actual_s"])
        for row in predictions
    ]
    return {
        "n": len(errors),
        "mae_s": sum(abs(error) for error in errors) / len(errors),
        "rmse_s": math.sqrt(
            sum(error * error for error in errors) / len(errors)
        ),
        "bias_s": sum(errors) / len(errors),
    }


def grouped_cross_validation(rows):
    """Leave one entire geometry group out per fold."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["geometry_group"]].append(row)

    predictions = []
    for held_group in sorted(groups):
        held_rows = groups[held_group]
        training_rows = [
            row for row in rows
            if row["geometry_group"] != held_group
        ]

        if len(training_rows) < 7:
            raise ValueError(
                f"Insufficient training rows when holding out {held_group}"
            )

        for model_name in MODEL_NAMES:
            model = fit_model(training_rows, model_name, alpha=ALPHA)

            for row in held_rows:
                actual = number(row, "actual_runtime_seconds")
                predicted = predict(model, row)
                predictions.append({
                    "model": model_name,
                    "file": row["file"],
                    "geometry_group": held_group,
                    "actual_s": actual,
                    "predicted_s": predicted,
                    "error_s": predicted - actual,
                })

    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("audit_csv", type=Path)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/machine_cycle_calibration/runtime_v2_experiment"),
    )
    parser.add_argument("--anomaly-file", default=ANOMALY_DEFAULT)
    args = parser.parse_args()

    training, anomaly, eligible, groups = load_cohort(
        args.batch_summary_csv,
        args.audit_csv,
        args.anomaly_file,
    )

    cv_predictions = grouped_cross_validation(training)

    summaries = []
    for model_name in MODEL_NAMES:
        subset = [
            row for row in cv_predictions if row["model"] == model_name
        ]
        summaries.append({
            "model": model_name,
            "validation": "leave_one_geometry_group_out",
            **metrics(subset),
        })

    # The existing estimator's saved predictions are evaluated on the same
    # 16 jobs. These are reported production-estimator outputs, not refits.
    existing_predictions = []
    missing_existing_predictions = []
    for row in training:
        predicted = optional_number(row, "predicted_runtime_seconds")
        if predicted is None:
            missing_existing_predictions.append(row["file"])
            continue
        existing_predictions.append({
            "file": row["file"],
            "actual_s": number(row, "actual_runtime_seconds"),
            "predicted_s": predicted,
        })
    existing_summary = {
        "model": "existing_estimator",
        "validation": "reported_predictions_on_available_subset_of_same_16_jobs",
        **metrics(existing_predictions),
        "missing_prediction_count": len(missing_existing_predictions),
        "missing_prediction_files": missing_existing_predictions,
    }
    summaries.append(existing_summary)

    # Fit on all 16 non-anomalous observations and predict the anomaly once.
    anomaly_predictions = []
    fitted_models = {}

    for model_name in MODEL_NAMES:
        model = fit_model(training, model_name, alpha=ALPHA)
        fitted_models[model_name] = model
        predicted = predict(model, anomaly)
        anomaly_predictions.append({
            "model": model_name,
            "file": anomaly["file"],
            "actual_s": number(anomaly, "actual_runtime_seconds"),
            "predicted_s": predicted,
            "error_s": predicted - number(
                anomaly, "actual_runtime_seconds"
            ),
        })

    anomaly_actual = number(anomaly, "actual_runtime_seconds")
    anomaly_existing = optional_number(anomaly, "predicted_runtime_seconds")
    if anomaly_existing is not None:
        anomaly_predictions.append({
            "model": "existing_estimator",
            "file": anomaly["file"],
            "actual_s": anomaly_actual,
            "predicted_s": anomaly_existing,
            "error_s": anomaly_existing - anomaly_actual,
        })

    args.output_dir.mkdir(parents=True, exist_ok=True)

    cv_fields = [
        "model", "file", "geometry_group",
        "actual_s", "predicted_s", "error_s",
    ]
    with (args.output_dir / "grouped_cv_predictions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=cv_fields)
        writer.writeheader()
        writer.writerows(cv_predictions)

    anomaly_fields = [
        "model", "file", "actual_s", "predicted_s", "error_s",
    ]
    with (args.output_dir / "anomaly_predictions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=anomaly_fields)
        writer.writeheader()
        writer.writerows(anomaly_predictions)

    result = {
        "status": "experimental_grouped_validation_only",
        "model_version": 2,
        "alpha": ALPHA,
        "eligible_observations": len(eligible),
        "non_anomalous_training_observations": len(training),
        "held_out_anomaly": anomaly["file"],
        "geometry_groups": len(groups),
        "repeated_geometry_groups": {
            group: [row["file"] for row in rows]
            for group, rows in groups.items()
            if len(rows) > 1
        },
        "condition_counts": dict(Counter(
            f'{row["machine"]} / JcT {row["jct_condition_resolved"]}'
            for row in training
        )),
        "cross_validation": summaries,
        "anomaly_predictions": anomaly_predictions,
        "fitted_models": fitted_models,
        "interpretation_limits": [
            "Targets are complete machine-cycle durations, not laser-on time.",
            "Grouped validation keeps repeated geometry observations together.",
            "The 49m30s observation is excluded from fitting and cross-validation.",
            "JcT and Optim Vectors are not treated as independent effects.",
            "Condition effects are observational and confounded with job differences.",
            "Only 16 non-anomalous jobs are available; results are exploratory.",
            "Existing-estimator scores use its saved predictions on the same 16 jobs.",
            "No model selection, production integration, or source-data modification occurs.",
        ],
    }

    (args.output_dir / "runtime_v2_metrics.json").write_text(
        json.dumps(result, indent=2) + "\n",
        encoding="utf-8",
    )

    print("RUNTIME ESTIMATOR V2 — GROUPED EXPERIMENT")
    print(f"Eligible observations: {len(eligible)}")
    print(f"Non-anomalous training observations: {len(training)}")
    print(f"Geometry groups: {len(groups)}")
    print(f"Repeated geometry groups: {len(result['repeated_geometry_groups'])}")
    print(f"Fixed ridge alpha: {ALPHA}")
    print(
        "Existing-estimator predictions available: "
        f"{existing_summary['n']}/16; missing: "
        f"{existing_summary['missing_prediction_count']}"
    )

    print("\nGrouped cross-validation")
    print("Model / n / MAE s / RMSE s / bias s")
    for item in summaries:
        print(
            f"{item['model']} / {item['n']} / "
            f"{format_metric(item['mae_s'])} / "
            f"{format_metric(item['rmse_s'])} / "
            f"{format_metric(item['bias_s'])}"
        )

    print("\nHeld-out anomaly — trained on 16 other jobs")
    print("Model / actual / predicted / error")
    for item in anomaly_predictions:
        print(
            f"{item['model']} / {item['actual_s']:.1f}s / "
            f"{item['predicted_s']:.1f}s / {item['error_s']:+.1f}s"
        )

    print(f"\nOutputs: {args.output_dir}")
    print("No production estimator or source data modified.")


if __name__ == "__main__":
    main()
