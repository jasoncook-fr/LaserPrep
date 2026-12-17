"""Experimental additive runtime candidate with separate cut/vector terms.

The model predicts complete machine-cycle seconds for eligible vector-only jobs.
Its fitted cut/vector coefficients are empirical whole-cycle contributions,
not independently measured laser-on speeds. Condition offsets are observational
adjustments and may absorb material/profile/job differences.

Condition coding uses 60W/JcT ON as the reference. The other three valid paired
conditions are represented by indicator features, avoiding a redundant set of
four indicators plus an intercept.
"""
from __future__ import annotations

import math

CONDITIONS = (
    ("60W", "JcT ON"),
    ("60W", "JcT OFF"),
    ("100W", "JcT ON"),
    ("100W", "JcT OFF"),
)
REFERENCE_CONDITION = CONDITIONS[0]
FEATURE_NAMES = (
    "cut_length_km",
    "vector_length_km",
    "condition_60W_JcT_OFF",
    "condition_100W_JcT_ON",
    "condition_100W_JcT_OFF",
)


def feature_vector(row):
    condition = (row["machine"], row["jct_condition"])
    if condition not in CONDITIONS:
        raise ValueError(f"Unsupported machine condition: {condition!r}")
    return [
        float(row["cut_length_mm"]) / 1_000_000.0,
        float(row["vector_length_mm"]) / 1_000_000.0,
        *[1.0 if condition == item else 0.0 for item in CONDITIONS[1:]],
    ]


def _solve(matrix, vector):
    a = [list(map(float, row)) + [float(rhs)]
         for row, rhs in zip(matrix, vector)]
    n = len(a)
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("Singular regression system.")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [value / scale for value in a[col]]
        for r in range(n):
            if r == col:
                continue
            factor = a[r][col]
            if factor:
                a[r] = [x - factor * y for x, y in zip(a[r], a[col])]
    return [a[i][-1] for i in range(n)]


def fit_model(rows, alpha=1.0):
    """Fit standardized ridge regression with an unpenalized intercept."""
    if alpha < 0:
        raise ValueError("alpha must be non-negative")
    if len(rows) < 7:
        raise ValueError("At least 7 eligible observations are required.")
    raw = [feature_vector(row) for row in rows]
    targets = [float(row["actual_runtime_seconds"]) for row in rows]
    means = [sum(column) / len(column) for column in zip(*raw)]
    scales = []
    for index, mean in enumerate(means):
        variance = sum((values[index] - mean) ** 2 for values in raw) / len(raw)
        scales.append(math.sqrt(variance) or 1.0)
    design = [
        [1.0] + [(value - means[j]) / scales[j]
                 for j, value in enumerate(row)]
        for row in raw
    ]
    width = len(design[0])
    gram = [[sum(row[i] * row[j] for row in design)
             for j in range(width)] for i in range(width)]
    for index in range(1, width):
        gram[index][index] += alpha
    rhs = [sum(row[j] * target for row, target in zip(design, targets))
           for j in range(width)]
    coefficients = _solve(gram, rhs)
    raw_slopes = [coefficients[i + 1] / scales[i]
                  for i in range(len(FEATURE_NAMES))]
    raw_intercept = coefficients[0] - sum(
        raw_slopes[i] * means[i] for i in range(len(FEATURE_NAMES))
    )
    condition_adjustments = {
        "condition_60W_JcT_ON_reference": 0.0,
        **{
            name: raw_slopes[index + 2]
            for index, name in enumerate(FEATURE_NAMES[2:])
        },
    }
    return {
        "model_version": 2,
        "model_type": "additive_cut_vector_reference_condition_ridge",
        "reference_condition": {
            "machine": REFERENCE_CONDITION[0],
            "jct_condition": REFERENCE_CONDITION[1],
        },
        "alpha": float(alpha),
        "feature_names": list(FEATURE_NAMES),
        "feature_means": means,
        "feature_scales": scales,
        "coefficients": coefficients,
        "interpretable_coefficients": {
            "cut_complete_cycle_contribution_s_per_km": raw_slopes[0],
            "vector_complete_cycle_contribution_s_per_km": raw_slopes[1],
            "condition_adjustments_s_relative_to_60W_JcT_ON": condition_adjustments,
            "fitted_intercept_s_at_zero_lengths_for_reference_condition": raw_intercept,
        },
        "training_observations": len(rows),
        "timing_scope": "complete_machine_cycle",
        "scope": "eligible vector-only jobs; complete geometry; known machine/JcT condition",
        "not_for_production": True,
        "interpretation_warning": (
            "Coefficients are empirical complete-cycle contributions, not physical "
            "laser-on speeds. Condition adjustments are regularized differences "
            "relative to 60W/JcT ON; the intercept is an observational term, not "
            "independently measured overhead."
        ),
    }


def predict(model, row):
    raw = feature_vector(row)
    standardized = [
        (value - model["feature_means"][index]) /
        model["feature_scales"][index]
        for index, value in enumerate(raw)
    ]
    prediction = model["coefficients"][0] + sum(
        coefficient * value
        for coefficient, value in zip(model["coefficients"][1:], standardized)
    )
    return max(0.0, prediction)


def score_predictions(predictions):
    errors = [item["predicted_s"] - item["actual_s"] for item in predictions]
    absolute = sorted(abs(error) for error in errors)
    if not errors:
        return {"n": 0, "mae_s": None, "rmse_s": None,
                "mean_error_s": None, "median_absolute_error_s": None}
    middle = len(absolute) // 2
    median = (absolute[middle] if len(absolute) % 2 else
              (absolute[middle - 1] + absolute[middle]) / 2)
    return {
        "n": len(errors),
        "mae_s": sum(absolute) / len(absolute),
        "rmse_s": math.sqrt(sum(error * error for error in errors) / len(errors)),
        "mean_error_s": sum(errors) / len(errors),
        "median_absolute_error_s": median,
    }


def cross_validate(rows, alpha=1.0, method="leave_one_job_out"):
    if method == "leave_one_job_out":
        folds = [
            (rows[:index] + rows[index + 1:], [row])
            for index, row in enumerate(rows)
        ]
    elif method == "leave_one_condition_out":
        folds = []
        for condition in CONDITIONS:
            held_out = [row for row in rows
                        if (row["machine"], row["jct_condition"]) == condition]
            training = [row for row in rows if row not in held_out]
            if held_out and len(training) >= 7:
                folds.append((training, held_out))
    else:
        raise ValueError(f"Unknown validation method: {method}")

    predictions = []
    for training, held_out_rows in folds:
        model = fit_model(training, alpha=alpha)
        for row in held_out_rows:
            actual = float(row["actual_runtime_seconds"])
            predictions.append({
                "file": row.get("file", ""),
                "machine": row["machine"],
                "jct_condition": row["jct_condition"],
                "actual_s": actual,
                "predicted_s": predict(model, row),
            })
    return score_predictions(predictions), predictions
