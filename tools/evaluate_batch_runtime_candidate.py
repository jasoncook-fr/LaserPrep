#!/usr/bin/env python3
"""Evaluate an isolated, job-level runtime model against batch observations.

This is research code only. It does not modify or feed the production estimator.
The model is deliberately small: cut length, vector length, total segment count,
machine, and the paired OPT_ON/OPT_OFF condition. It uses leave-one-job-out and
leave-one-condition-out validation to expose how unstable a small dataset is.

Usage:
  python tools/evaluate_batch_runtime_candidate.py path/to/batch_runtime_summary.csv
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

FEATURES = ("cut_km", "vector_km", "segments_k", "machine_100w", "opt_on")


def solve(matrix, vector):
    """Solve a small dense linear system using Gaussian elimination."""
    a = [list(map(float, row)) + [float(value)] for row, value in zip(matrix, vector)]
    n = len(a)
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(a[row][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("Singular regression system.")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [value / scale for value in a[col]]
        for row in range(n):
            if row == col:
                continue
            factor = a[row][col]
            a[row] = [x - factor * y for x, y in zip(a[row], a[col])]
    return [a[row][-1] for row in range(n)]


def features(row):
    machine = str(row.get("machine", "")).strip()
    condition = str(row.get("jct_condition", "")).strip()
    if machine not in ("60W", "100W") or condition not in ("JcT ON", "JcT OFF"):
        return None
    try:
        cut = float(row["cut_length_mm"])
        vector = float(row["vector_length_mm"])
        segments = float(row["total_segment_count"])
    except (KeyError, TypeError, ValueError):
        return None
    if min(cut, vector, segments) < 0:
        return None
    return [cut / 1000.0, vector / 1000.0, segments / 1000.0,
            1.0 if machine == "100W" else 0.0,
            1.0 if condition == "JcT ON" else 0.0]


def fit(rows, alpha=1.0):
    x = [features(row) for row in rows]
    if any(values is None for values in x):
        raise ValueError("Training rows contain missing model features.")
    y = [float(row["actual_runtime_seconds"]) for row in rows]
    if len(rows) <= len(FEATURES):
        raise ValueError("Not enough jobs to fit the candidate model.")
    means = [sum(row[j] for row in x) / len(x) for j in range(len(FEATURES))]
    scales = []
    for j in range(len(FEATURES)):
        variance = sum((row[j] - means[j]) ** 2 for row in x) / len(x)
        scales.append(math.sqrt(variance) or 1.0)
    z = [[(row[j] - means[j]) / scales[j] for j in range(len(FEATURES))] for row in x]
    y_mean = sum(y) / len(y)
    gram = [[sum(row[i] * row[j] for row in z) + (alpha if i == j else 0.0)
             for j in range(len(FEATURES))] for i in range(len(FEATURES))]
    rhs = [sum(row[j] * (target - y_mean) for row, target in zip(z, y))
           for j in range(len(FEATURES))]
    beta = solve(gram, rhs)
    return {"means": means, "scales": scales, "beta": beta, "intercept": y_mean}


def predict(model, row):
    x = features(row)
    if x is None:
        raise ValueError("Row has missing or unknown model features.")
    return model["intercept"] + sum(
        coefficient * (value - mean) / scale
        for coefficient, value, mean, scale
        in zip(model["beta"], x, model["means"], model["scales"])
    )


def metrics(actual, predicted):
    errors = [p - a for a, p in zip(actual, predicted)]
    return {
        "n": len(errors),
        "mae": sum(abs(e) for e in errors) / len(errors),
        "rmse": math.sqrt(sum(e * e for e in errors) / len(errors)),
        "bias": sum(errors) / len(errors),
    }


def load_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        raw = list(csv.DictReader(handle))
    usable = []
    for row in raw:
        try:
            actual = float(row["actual_runtime_seconds"])
        except (KeyError, TypeError, ValueError):
            continue
        if row.get("analysis_status", "ok") != "ok" or features(row) is None:
            continue
        row["actual_runtime_seconds"] = actual
        usable.append(row)
    return raw, usable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_csv", type=Path)
    parser.add_argument("--ridge", type=float, default=1.0)
    args = parser.parse_args()
    if args.ridge < 0:
        parser.error("--ridge must be non-negative")
    raw, rows = load_rows(args.batch_csv)
    if len(rows) <= len(FEATURES):
        parser.error("Too few complete, known-condition jobs for this model.")
    actual = [row["actual_runtime_seconds"] for row in rows]

    old_pairs = []
    for row in rows:
        try:
            old_pairs.append((float(row["actual_runtime_seconds"]),
                              float(row["predicted_runtime_seconds"])))
        except (KeyError, TypeError, ValueError):
            pass
    old = metrics([pair[0] for pair in old_pairs], [pair[1] for pair in old_pairs])

    loo_predictions = []
    for index, row in enumerate(rows):
        training = rows[:index] + rows[index + 1:]
        loo_predictions.append(predict(fit(training, args.ridge), row))
    loo = metrics(actual, loo_predictions)

    groups = [(row["machine"], row["jct_condition"]) for row in rows]
    group_results = []
    for group in sorted(set(groups)):
        test = [row for row, value in zip(rows, groups) if value == group]
        training = [row for row, value in zip(rows, groups) if value != group]
        if len(training) <= len(FEATURES):
            continue
        predictions = [predict(fit(training, args.ridge), row) for row in test]
        result = metrics([row["actual_runtime_seconds"] for row in test], predictions)
        group_results.append((group, result))

    full = fit(rows, args.ridge)
    print("EXPERIMENTAL JOB-LEVEL RUNTIME MODEL")
    print("=" * 44)
    print(f"CSV rows: {len(raw)} | usable known-condition jobs: {len(rows)}")
    print("Features: " + ", ".join(FEATURES))
    print(f"Ridge alpha: {args.ridge}")
    print("\nExisting estimator on paired rows:")
    print(f"  n={old['n']}  MAE={old['mae']:.1f}s  RMSE={old['rmse']:.1f}s  bias={old['bias']:+.1f}s")
    print("Candidate leave-one-job-out:")
    print(f"  n={loo['n']}  MAE={loo['mae']:.1f}s  RMSE={loo['rmse']:.1f}s  bias={loo['bias']:+.1f}s")
    print("Leave-one-machine-condition-out:")
    for group, result in group_results:
        print(f"  {group[0]} {group[1]}: n={result['n']} MAE={result['mae']:.1f}s bias={result['bias']:+.1f}s")
    print("\nFitted standardized coefficients (descriptive; not production coefficients):")
    for name, value in zip(FEATURES, full["beta"]):
        print(f"  {name}: {value:+.2f}")
    print("\nCAUTIONS:")
    print("- This is a small, heterogeneous sample of real jobs, not an independent test set.")
    print("- Leave-one-job-out validation is optimistic when jobs share machine/profile conditions.")
    print("- Leave-one-condition-out results are the more important generalization warning.")
    print("- Material/profile settings, fill behavior, path ordering and overhead are not fully represented.")
    print("- Do not use this model for bookings or production decisions.")
    print("- No production estimator coefficients or workflow behavior were changed.")


if __name__ == "__main__":
    main()
