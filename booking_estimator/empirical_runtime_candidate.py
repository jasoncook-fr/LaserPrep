"""Experimental job-level runtime model trained from batch observations.

This candidate is deliberately separate from production estimation. It predicts
complete machine-cycle duration for vector-only jobs with complete geometry,
known machine/JcT condition, and no filled engraving. It is not a laser-on rate.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

FEATURE_NAMES = ("cut_length_km", "vector_length_km", "segments_k", "machine_100w", "opt_off")


def _number(row, key):
    try:
        value = float(row.get(key, ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def eligible_rows(rows):
    """Select complete vector-only observations with explicit machine condition."""
    selected = []
    for row in rows:
        actual = _number(row, "actual_runtime_seconds")
        cut = _number(row, "cut_length_mm")
        vector = _number(row, "vector_length_mm")
        segments = _number(row, "total_segment_count")
        fill = _number(row, "fill_area_mm2")
        unmeasured = _number(row, "fill_area_unmeasured_element_count")
        if actual is None or actual <= 0 or cut is None or vector is None or segments is None:
            continue
        if fill is None or fill != 0 or unmeasured != 0:
            continue
        if row.get("analysis_status") != "ok" or row.get("coverage_status") != "complete":
            continue
        if row.get("machine") not in ("60W", "100W"):
            continue
        if row.get("jct_condition") not in ("JcT ON", "JcT OFF"):
            continue
        unmapped = _number(row, "unmapped_length_mm")
        if unmapped is None or unmapped > 50.0:
            continue
        selected.append(dict(row))
    return selected


def feature_vector(row):
    return [
        float(row["cut_length_mm"]) / 1000.0,
        float(row["vector_length_mm"]) / 1000.0,
        float(row["total_segment_count"]) / 1000.0,
        1.0 if row["machine"] == "100W" else 0.0,
        1.0 if row["jct_condition"] == "JcT OFF" else 0.0,
    ]


def _solve(matrix, vector):
    """Solve a small dense linear system with pivoted Gauss-Jordan elimination."""
    a = [list(map(float, row)) + [float(rhs)] for row, rhs in zip(matrix, vector)]
    n = len(a)
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("Singular regression system; more observations are required.")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [v / scale for v in a[col]]
        for r in range(n):
            if r == col:
                continue
            factor = a[r][col]
            if factor:
                a[r] = [x - factor * y for x, y in zip(a[r], a[col])]
    return [a[i][-1] for i in range(n)]


def fit_model(rows, alpha=1.0):
    """Fit standardized ridge regression; intercept is not penalized."""
    if alpha < 0:
        raise ValueError("alpha must be non-negative")
    if len(rows) < 7:
        raise ValueError("At least 7 eligible observations are required.")
    raw = [feature_vector(row) for row in rows]
    targets = [float(row["actual_runtime_seconds"]) for row in rows]
    means = [sum(col) / len(col) for col in zip(*raw)]
    scales = []
    for j, mean in enumerate(means):
        variance = sum((x[j] - mean) ** 2 for x in raw) / len(raw)
        scales.append(math.sqrt(variance) or 1.0)
    x = [[1.0] + [(v - means[j]) / scales[j] for j, v in enumerate(row)] for row in raw]
    p = len(x[0])
    gram = [[sum(row[i] * row[j] for row in x) for j in range(p)] for i in range(p)]
    for j in range(1, p):
        gram[j][j] += alpha
    rhs = [sum(row[j] * y for row, y in zip(x, targets)) for j in range(p)]
    coefficients = _solve(gram, rhs)
    return {
        "model_version": 1,
        "model_type": "standardized_ridge",
        "alpha": float(alpha),
        "feature_names": list(FEATURE_NAMES),
        "feature_means": means,
        "feature_scales": scales,
        "coefficients": coefficients,
        "training_observations": len(rows),
        "timing_scope": "complete_machine_cycle",
        "scope": "vector-only jobs; complete geometry; known machine and JcT condition; <=50 mm unmapped length",
        "not_for_production": True,
    }


def predict(model, row):
    raw = feature_vector(row)
    standardized = [(v - model["feature_means"][j]) / model["feature_scales"][j] for j, v in enumerate(raw)]
    value = model["coefficients"][0] + sum(c * x for c, x in zip(model["coefficients"][1:], standardized))
    return max(0.0, value)


def leave_one_out(rows, alpha=1.0):
    predictions = []
    for index, held_out in enumerate(rows):
        training = rows[:index] + rows[index + 1:]
        model = fit_model(training, alpha=alpha)
        predicted = predict(model, held_out)
        actual = float(held_out["actual_runtime_seconds"])
        predictions.append({"file": held_out.get("file", str(index)), "actual_s": actual,
                            "predicted_s": predicted, "error_s": predicted - actual})
    return predictions


def metrics(predictions):
    errors = [item["error_s"] for item in predictions]
    absolute = [abs(value) for value in errors]
    return {
        "n": len(errors),
        "mae_s": sum(absolute) / len(absolute),
        "rmse_s": math.sqrt(sum(value * value for value in errors) / len(errors)),
        "mean_error_s": sum(errors) / len(errors),
        "median_absolute_error_s": (sorted(absolute)[(len(absolute) - 1) // 2] + sorted(absolute)[len(absolute) // 2]) / 2,
    }


def fit_csv(input_path, output_path=None, alpha=1.0):
    with Path(input_path).open(newline="", encoding="utf-8-sig") as handle:
        rows = eligible_rows(csv.DictReader(handle))
    if len(rows) < 7:
        raise ValueError(f"Only {len(rows)} eligible jobs; at least 7 are required.")
    cv = leave_one_out(rows, alpha=alpha)
    model = fit_model(rows, alpha=alpha)
    model["validation"] = {"method": "leave_one_job_out", **metrics(cv)}
    model["eligible_files"] = [row.get("file", "") for row in rows]
    if output_path:
        Path(output_path).write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    return model, cv
