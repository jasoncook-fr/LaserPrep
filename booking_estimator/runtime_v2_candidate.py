"""Experimental runtime estimator v2.

Research-only regression candidates for complete machine-cycle duration.
This module is isolated from the production estimator.

Models:
  distance:  cut length + vector length
  geometry:  distance + total segment count
  condition: geometry + combined machine/JcT condition

JcT and Optim Vectors are not modelled as independent effects: the current
batch observations do not independently vary those settings.
"""
from __future__ import annotations

import math

ALPHA = 1.0

FEATURES = {
    "distance": (
        "cut_length_km",
        "vector_length_km",
    ),
    "geometry": (
        "cut_length_km",
        "vector_length_km",
        "segments_k",
    ),
    "condition": (
        "cut_length_km",
        "vector_length_km",
        "segments_k",
        "condition_60W_JcT_OFF",
        "condition_100W_JcT_ON",
    ),
}


def feature_vector(row, model_name):
    """Return the raw feature vector for a named candidate."""
    if model_name not in FEATURES:
        raise ValueError(f"Unknown model: {model_name}")

    values = {
        "cut_length_km": float(row["cut_length_mm"]) / 1_000_000.0,
        "vector_length_km": float(row["vector_length_mm"]) / 1_000_000.0,
        "segments_k": float(row["total_segment_count"]) / 1_000.0,
        "condition_60W_JcT_OFF": 0.0,
        "condition_100W_JcT_ON": 0.0,
    }

    # Machine/JcT metadata is not an input to the distance or geometry
    # candidates. Do not reject otherwise usable observations just because
    # their manually managed JcT state is unknown.
    if model_name == "condition":
        condition = (
            str(row["machine"]).strip(),
            str(row["jct_condition_resolved"]).strip().upper(),
        )

        if condition == ("60W", "OFF"):
            values["condition_60W_JcT_OFF"] = 1.0
        elif condition == ("100W", "ON"):
            values["condition_100W_JcT_ON"] = 1.0
        elif condition != ("60W", "ON"):
            raise ValueError(f"Unsupported machine/JcT condition: {condition!r}")

    return [values[name] for name in FEATURES[model_name]]


def _solve(matrix, vector):
    """Solve a small dense linear system using pivoted Gauss-Jordan."""
    a = [
        list(map(float, row)) + [float(rhs)]
        for row, rhs in zip(matrix, vector)
    ]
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
                a[r] = [
                    x - factor * y
                    for x, y in zip(a[r], a[col])
                ]

    return [a[i][-1] for i in range(n)]


def fit_model(rows, model_name, alpha=ALPHA):
    """Fit standardized ridge regression with an unpenalized intercept."""
    if alpha < 0:
        raise ValueError("alpha must be non-negative")
    if len(rows) < 4:
        raise ValueError("At least 4 training observations are required for this exploratory candidate.")

    raw = [feature_vector(row, model_name) for row in rows]
    targets = [float(row["actual_runtime_seconds"]) for row in rows]
    width = len(raw[0])
    if len(rows) < width + 1:
        raise ValueError(
            f"{model_name} requires at least {width + 1} observations; "
            f"received {len(rows)}."
        )

    means = [
        sum(row[j] for row in raw) / len(raw)
        for j in range(width)
    ]

    scales = []
    for j in range(width):
        variance = sum(
            (row[j] - means[j]) ** 2 for row in raw
        ) / len(raw)
        scales.append(math.sqrt(variance) or 1.0)

    standardized = [
        [(value - means[j]) / scales[j] for j, value in enumerate(row)]
        for row in raw
    ]

    target_mean = sum(targets) / len(targets)

    gram = [
        [
            sum(row[i] * row[j] for row in standardized)
            + (alpha if i == j else 0.0)
            for j in range(width)
        ]
        for i in range(width)
    ]

    rhs = [
        sum(
            row[j] * (target - target_mean)
            for row, target in zip(standardized, targets)
        )
        for j in range(width)
    ]

    coefficients = _solve(gram, rhs)

    return {
        "model_version": 2,
        "model_name": model_name,
        "model_type": "standardized_ridge",
        "alpha": float(alpha),
        "feature_names": list(FEATURES[model_name]),
        "feature_means": means,
        "feature_scales": scales,
        "coefficients": coefficients,
        "intercept": target_mean,
        "training_observations": len(rows),
        "timing_scope": "complete_machine_cycle",
        "not_for_production": True,
    }


def predict_raw(model, row):
    """Return the unconstrained regression output in complete-cycle seconds."""
    raw = feature_vector(row, model["model_name"])
    standardized = [
        (value - model["feature_means"][j]) /
        model["feature_scales"][j]
        for j, value in enumerate(raw)
    ]

    return model["intercept"] + sum(
        coefficient * value
        for coefficient, value in zip(model["coefficients"], standardized)
    )


def predict(model, row):
    """Predict non-negative complete machine-cycle seconds (legacy wrapper)."""
    return max(0.0, predict_raw(model, row))
