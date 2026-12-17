#!/usr/bin/env python3
"""Compare cautious feature extensions for the experimental job runtime model.

Research-only diagnostic. It does not modify production estimation or write a
deployable estimator. Uses the same eligible vector-only rows as the current
empirical candidate and compares feature sets with fixed ridge alpha.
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

from booking_estimator.empirical_runtime_candidate import eligible_rows, feature_vector

ALPHA = 1.0


def _features(row, variant):
    base = feature_vector(row)
    line = float(row["line_segment_count"]) / 1000.0
    cubic = float(row["cubic_segment_count"]) / 1000.0
    total_segments = float(row["total_segment_count"])
    cubic_fraction = cubic * 1000.0 / total_segments if total_segments else 0.0
    if variant == "baseline":
        return base
    if variant == "split_line_cubic":
        return [base[0], base[1], line, cubic, base[3], base[4]]
    if variant == "cubic_fraction":
        return [*base, cubic_fraction]
    if variant == "material_thickness":
        material = str(row.get("material_code", "")).strip().upper()
        thickness = float(row["material_thickness_mm"])
        return [*base, 1.0 if material == "CB" else 0.0, thickness]
    raise ValueError(f"Unknown feature variant: {variant}")


def _solve(matrix, vector):
    a = [list(map(float, row)) + [float(rhs)] for row, rhs in zip(matrix, vector)]
    n = len(a)
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("Singular regression system.")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [v / scale for v in a[col]]
        for r in range(n):
            if r != col:
                factor = a[r][col]
                if factor:
                    a[r] = [x - factor * y for x, y in zip(a[r], a[col])]
    return [a[i][-1] for i in range(n)]


def _fit(rows, variant):
    raw = [_features(row, variant) for row in rows]
    y = [float(row["actual_runtime_seconds"]) for row in rows]
    means = [sum(col) / len(col) for col in zip(*raw)]
    scales = []
    for j, mean in enumerate(means):
        variance = sum((x[j] - mean) ** 2 for x in raw) / len(raw)
        scales.append(math.sqrt(variance) or 1.0)
    x = [[1.0] + [(v - means[j]) / scales[j] for j, v in enumerate(row)]
         for row in raw]
    p = len(x[0])
    gram = [[sum(row[i] * row[j] for row in x) for j in range(p)]
            for i in range(p)]
    for j in range(1, p):
        gram[j][j] += ALPHA
    rhs = [sum(row[j] * target for row, target in zip(x, y))
           for j in range(p)]
    return means, scales, _solve(gram, rhs)


def _predict(model, row, variant):
    means, scales, coefficients = model
    raw = _features(row, variant)
    standardized = [(value - means[j]) / scales[j]
                    for j, value in enumerate(raw)]
    return max(0.0, coefficients[0] +
               sum(c * x for c, x in zip(coefficients[1:], standardized)))


def _score(rows, variant, validation):
    folds = []
    if validation == "leave_one_job_out":
        for i in range(len(rows)):
            folds.append((rows[:i] + rows[i + 1:], [rows[i]]))
    elif validation == "leave_one_condition_out":
        groups = defaultdict(list)
        for row in rows:
            groups[(row["machine"], row["jct_condition"])].append(row)
        for key, held_out in sorted(groups.items()):
            training = [r for r in rows if (r["machine"], r["jct_condition"]) != key]
            if len(training) >= 7:
                folds.append((training, held_out))
    else:
        raise ValueError(validation)

    predictions = []
    for training, held_out_rows in folds:
        if len(training) < 7:
            continue
        model = _fit(training, variant)
        for row in held_out_rows:
            actual = float(row["actual_runtime_seconds"])
            predicted = _predict(model, row, variant)
            predictions.append({
                "variant": variant,
                "validation": validation,
                "file": row.get("file", ""),
                "machine": row["machine"],
                "jct_condition": row["jct_condition"],
                "actual_s": actual,
                "predicted_s": predicted,
                "error_s": predicted - actual,
            })
    errors = [p["error_s"] for p in predictions]
    absolute = sorted(abs(e) for e in errors)
    if not errors:
        return {"n": 0, "mae_s": None, "rmse_s": None,
                "mean_error_s": None, "median_absolute_error_s": None}, predictions
    mid = len(absolute) // 2
    median = absolute[mid] if len(absolute) % 2 else (absolute[mid - 1] + absolute[mid]) / 2
    return {
        "n": len(errors),
        "mae_s": sum(absolute) / len(absolute),
        "rmse_s": math.sqrt(sum(e * e for e in errors) / len(errors)),
        "mean_error_s": sum(errors) / len(errors),
        "median_absolute_error_s": median,
    }, predictions


def run(input_csv):
    with Path(input_csv).open(newline="", encoding="utf-8-sig") as handle:
        raw = list(csv.DictReader(handle))
    rows = eligible_rows(raw)
    variants = ["baseline", "split_line_cubic", "cubic_fraction"]
    results = []
    predictions = []
    for variant in variants:
        for validation in ("leave_one_job_out", "leave_one_condition_out"):
            metrics, rows_predicted = _score(rows, variant, validation)
            results.append({"variant": variant, "validation": validation, **metrics})
            predictions.extend(rows_predicted)

    metadata_rows = [
        row for row in rows
        if row.get("material_code") not in (None, "")
        and row.get("material_thickness_mm") not in (None, "")
    ]
    for validation in ("leave_one_job_out", "leave_one_condition_out"):
        base_metrics, base_predictions = _score(metadata_rows, "baseline", validation)
        meta_metrics, meta_predictions = _score(metadata_rows, "material_thickness", validation)
        results.extend([
            {"variant": "baseline_metadata_subset", "validation": validation,
             **base_metrics},
            {"variant": "material_thickness", "validation": validation,
             **meta_metrics},
        ])
        predictions.extend(base_predictions)
        predictions.extend(meta_predictions)

    return {
        "raw_rows": len(raw),
        "eligible_jobs": len(rows),
        "condition_counts": {
            f"{machine} {condition}": sum(
                r["machine"] == machine and r["jct_condition"] == condition for r in rows
            )
            for machine, condition in sorted({
                (r["machine"], r["jct_condition"]) for r in rows
            })
        },
        "metadata_subset_jobs": len(metadata_rows),
        "alpha": ALPHA,
        "results": results,
        "predictions": predictions,
        "status": "diagnostic_only_no_model_selected",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=Path("data/machine_cycle_calibration/feature_diagnostics"))
    args = parser.parse_args()
    result = run(args.batch_summary_csv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "metrics.json").write_text(
        json.dumps({k: v for k, v in result.items() if k != "predictions"}, indent=2) + "\n",
        encoding="utf-8")
    if result["predictions"]:
        with (args.output_dir / "cross_validation_predictions.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(result["predictions"][0]))
            writer.writeheader()
            writer.writerows(result["predictions"])
    print("EXPERIMENTAL FEATURE DIAGNOSTICS")
    print(f"Eligible vector-only jobs: {result['eligible_jobs']}")
    print(f"Known material/thickness subset: {result['metadata_subset_jobs']}")
    print(f"Fixed ridge alpha: {ALPHA}")
    print("\nVariant / validation / n / MAE s / RMSE s / bias s")
    for row in result["results"]:
        print(f"{row['variant']} / {row['validation']} / {row['n']} / "
              f"{row['mae_s'] if row['mae_s'] is not None else 'n/a'} / "
              f"{row['rmse_s'] if row['rmse_s'] is not None else 'n/a'} / "
              f"{row['mean_error_s'] if row['mean_error_s'] is not None else 'n/a'}")
    print(f"\nOutputs: {args.output_dir}")
    print("No candidate selected; no production estimator changes.")


if __name__ == "__main__":
    main()
