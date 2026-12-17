#!/usr/bin/env python3
"""Explore SVG structure and operation-distribution features against runtime errors.

This research-only diagnostic uses the same eligible vector-only jobs and
cross-validation folds as the existing baseline/additive comparison. It
discovers geometry-related numeric columns present in the batch summary rather
than assuming one exact batch-summary schema.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.empirical_runtime_candidate import (
    eligible_rows, fit_model as fit_baseline, predict as predict_baseline,
)
from booking_estimator.decomposed_runtime_candidate import cross_validate as cross_validate_additive

ALPHA = 1.0
MODEL_NAMES = ("existing_baseline", "additive_cut_vector_condition")
FEATURE_PATTERN = re.compile(
    r"(path|element|segment|line|cubic|curve|bezier|color|colour|"
    r"blue|green|red|black|stroke|operation|layer|fill|closed|object)",
    re.IGNORECASE,
)
EXCLUDED_PATTERN = re.compile(
    r"(actual|predicted|error|runtime|duration|machine|condition|"
    r"material|thickness|power|speed|ppi|coverage|status|unmapped)",
    re.IGNORECASE,
)


def _number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _rank(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[order[k]] = rank
        i = j
    return ranks


def _pearson(x, y):
    if len(x) < 3:
        return None
    mx, my = sum(x) / len(x), sum(y) / len(y)
    dx, dy = [v - mx for v in x], [v - my for v in y]
    denominator = math.sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
    return sum(a * b for a, b in zip(dx, dy)) / denominator if denominator else None


def _spearman(x, y):
    if len(x) < 3:
        return None
    return _pearson(_rank(x), _rank(y))


def _discover_features(rows):
    if not rows:
        return []
    candidates = []
    for key in rows[0]:
        normalized = key.strip().lower()
        if not FEATURE_PATTERN.search(normalized) or EXCLUDED_PATTERN.search(normalized):
            continue
        values = [_number(row.get(key)) for row in rows]
        present = [v for v in values if v is not None]
        if len(present) >= 3 and len(set(present)) > 1:
            candidates.append(key)
    return candidates


def _baseline_predictions(rows, method):
    if method == "leave_one_job_out":
        folds = [(rows[:i] + rows[i + 1:], [rows[i]]) for i in range(len(rows))]
    elif method == "leave_one_condition_out":
        conditions = sorted({(r["machine"], r["jct_condition"]) for r in rows})
        folds = []
        for condition in conditions:
            held = [r for r in rows if (r["machine"], r["jct_condition"]) == condition]
            training = [r for r in rows if r not in held]
            if held and len(training) >= 7:
                folds.append((training, held))
    else:
        raise ValueError(method)

    output = []
    for training, held_rows in folds:
        model = fit_baseline(training, alpha=ALPHA)
        for row in held_rows:
            actual = float(row["actual_runtime_seconds"])
            predicted = predict_baseline(model, row)
            output.append({
                "validation": method, "model": "existing_baseline",
                "file": row.get("file", ""), "actual_s": actual,
                "predicted_s": predicted, "error_s": predicted - actual,
            })
    return output


def _geometry_record(row, discovered):
    record = {
        "file": row.get("file", ""),
        "machine": row["machine"],
        "jct_condition": row["jct_condition"],
        "actual_s": float(row["actual_runtime_seconds"]),
        "cut_length_mm": _number(row.get("cut_length_mm")),
        "vector_length_mm": _number(row.get("vector_length_mm")),
        "total_segment_count": _number(row.get("total_segment_count")),
        "line_segment_count": _number(row.get("line_segment_count")),
        "cubic_segment_count": _number(row.get("cubic_segment_count")),
        "svg_element_count": _number(row.get("svg_element_count")),
        "material_code": row.get("material_code", ""),
        "material_thickness_mm": _number(row.get("material_thickness_mm")),
    }
    for key in discovered:
        record[key] = _number(row.get(key))
    cut = record["cut_length_mm"]
    vector = record["vector_length_mm"]
    segments = record["total_segment_count"]
    if cut is not None and vector is not None:
        record["total_operation_length_mm"] = cut + vector
        record["vector_to_cut_length_ratio"] = vector / cut if cut else None
    else:
        record["total_operation_length_mm"] = None
        record["vector_to_cut_length_ratio"] = None
    if segments is not None and record["total_operation_length_mm"]:
        record["segments_per_total_km"] = (
            segments / (record["total_operation_length_mm"] / 1_000_000.0)
        )
    else:
        record["segments_per_total_km"] = None
    return record


def _correlations(predictions, features):
    result = []
    for feature in features:
        pairs = [(p.get(feature), p["absolute_error_s"]) for p in predictions]
        pairs = [(float(x), float(y)) for x, y in pairs
                 if x is not None and y is not None]
        result.append({
            "feature": feature,
            "n": len(pairs),
            "spearman_vs_absolute_error": _spearman(
                [p[0] for p in pairs], [p[1] for p in pairs]
            ),
        })
    return sorted(
        result,
        key=lambda item: (
            item["spearman_vs_absolute_error"] is not None,
            abs(item["spearman_vs_absolute_error"] or 0.0),
        ),
        reverse=True,
    )


def _group_summary(predictions, key):
    groups = defaultdict(list)
    for row in predictions:
        value = row.get(key)
        if value not in (None, ""):
            groups[str(value)].append(row)
    result = []
    for value, items in sorted(groups.items()):
        errors = [abs(item["error_s"]) for item in items]
        result.append({
            key: value,
            "n": len(items),
            "mae_s": sum(errors) / len(errors),
            "max_absolute_error_s": max(errors),
        })
    return result


def analyse(rows):
    discovered = _discover_features(rows)
    geometry = {row.get("file", ""): _geometry_record(row, discovered) for row in rows}
    predictions = []
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        predictions.extend(_baseline_predictions(rows, method))
        _, additive = cross_validate_additive(rows, alpha=ALPHA, method=method)
        for item in additive:
            predictions.append({
                "validation": method,
                "model": "additive_cut_vector_condition",
                **item,
                "error_s": item["predicted_s"] - item["actual_s"],
            })

    enriched = []
    for prediction in predictions:
        meta = geometry.get(prediction["file"])
        if meta is None:
            continue
        enriched.append({
            **meta, **prediction,
            "absolute_error_s": abs(prediction["error_s"]),
            "absolute_percentage_error": (
                abs(prediction["error_s"]) / prediction["actual_s"]
                if prediction["actual_s"] else None
            ),
        })

    features = [
        "cut_length_mm", "vector_length_mm", "total_operation_length_mm",
        "vector_to_cut_length_ratio", "total_segment_count",
        "line_segment_count", "cubic_segment_count", "svg_element_count",
        "segments_per_total_km", "material_thickness_mm",
        *discovered,
    ]
    # Stable de-duplication preserves the familiar geometry fields first.
    features = list(dict.fromkeys(features))

    comparison = []
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        paired = defaultdict(dict)
        for row in enriched:
            if row["validation"] == method:
                paired[row["file"]].update({row["model"]: row})
        for file, models in sorted(paired.items()):
            base = models.get("existing_baseline")
            additive = models.get("additive_cut_vector_condition")
            if base is None or additive is None:
                continue
            meta = geometry[file]
            comparison.append({
                **meta,
                "validation": method,
                "baseline_error_s": base["error_s"],
                "baseline_absolute_error_s": base["absolute_error_s"],
                "additive_error_s": additive["error_s"],
                "additive_absolute_error_s": additive["absolute_error_s"],
                "both_models_over_300s": (
                    base["absolute_error_s"] > 300 and additive["absolute_error_s"] > 300
                ),
                "both_models_over_600s": (
                    base["absolute_error_s"] > 600 and additive["absolute_error_s"] > 600
                ),
            })

    summaries = {}
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        for model in MODEL_NAMES:
            subset = [r for r in enriched
                      if r["validation"] == method and r["model"] == model]
            summaries[f"{model}__{method}"] = {
                "n": len(subset),
                "feature_correlations": _correlations(subset, features),
                "by_machine_condition": _group_summary(subset, "machine"),
                "by_material": _group_summary(subset, "material_code"),
            }

    return {
        "eligible_jobs": len(rows),
        "discovered_geometry_columns": discovered,
        "prediction_rows": enriched,
        "job_comparisons": comparison,
        "job_geometry": [geometry[file] for file in sorted(geometry)],
        "summaries": summaries,
        "interpretation_limits": [
            "The feature-column scan is heuristic: only numeric columns whose names look geometry/operation-related are included.",
            "A field's presence does not establish that it represents an independently measured physical operation.",
            "Columns with fewer than three distinct numeric values are excluded from correlations.",
            "Correlations use only 17 eligible jobs and are exploratory, not causal.",
            "Leave-one-condition-out uses only three represented conditions; 60W JcT OFF has two jobs.",
            "All actual runtimes are complete machine-cycle durations, not laser-on time.",
            "No new feature is added to either model, and no coefficient or production estimator is changed.",
        ],
        "status": "diagnostic_only_no_model_selected",
    }


def run(input_csv, output_dir):
    with Path(input_csv).open(newline="", encoding="utf-8-sig") as handle:
        raw = list(csv.DictReader(handle))
    rows = eligible_rows(raw)
    if len(rows) < 7:
        raise ValueError(f"Only {len(rows)} eligible jobs; at least 7 are required.")
    result = analyse(rows)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "metrics.json").write_text(
        json.dumps({k: v for k, v in result.items()
                    if k not in ("prediction_rows", "job_comparisons", "job_geometry")},
                   indent=2) + "\n",
        encoding="utf-8",
    )
    for filename, records in (
        ("cross_validation_structure_errors.csv", result["prediction_rows"]),
        ("structure_comparison_by_job.csv", result["job_comparisons"]),
        ("job_structure_features.csv", result["job_geometry"]),
    ):
        if records:
            with (output_dir / filename).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(records[0]))
                writer.writeheader()
                writer.writerows(records)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=Path("data/machine_cycle_calibration/svg_structure_diagnostics"))
    args = parser.parse_args()
    result = run(args.batch_summary_csv, args.output_dir)
    print("SVG STRUCTURE / OPERATION DISTRIBUTION DIAGNOSTICS")
    print(f"Eligible vector-only jobs: {result['eligible_jobs']}")
    print(f"Discovered numeric geometry/operation columns: {len(result['discovered_geometry_columns'])}")
    for field in result["discovered_geometry_columns"]:
        print(f"  {field}")
    print("\nModel / validation / n / MAE s / RMSE s / bias s")
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        for model in MODEL_NAMES:
            subset = [r for r in result["prediction_rows"]
                      if r["validation"] == method and r["model"] == model]
            if not subset:
                continue
            errors = [r["error_s"] for r in subset]
            mae = sum(abs(e) for e in errors) / len(errors)
            rmse = math.sqrt(sum(e * e for e in errors) / len(errors))
            bias = sum(errors) / len(errors)
            print(f"{model} / {method} / {len(errors)} / {mae:.1f} / {rmse:.1f} / {bias:.1f}")
    print("\nStrongest leave-one-job-out feature associations with absolute error:")
    for model in MODEL_NAMES:
        key = f"{model}__leave_one_job_out"
        print(f"{model}:")
        for item in result["summaries"][key]["feature_correlations"][:12]:
            rho = item["spearman_vs_absolute_error"]
            if rho is not None:
                print(f"  {item['feature']}: rho={rho:.3f} (n={item['n']})")
    print(f"\nOutputs: {args.output_dir}")
    print("Exploratory only; no model selected or production estimator changed.")


if __name__ == "__main__":
    main()
