#!/usr/bin/env python3
"""Diagnose which eligible jobs are difficult for experimental runtime models.

Rebuilds identical leave-one-job-out and leave-one-condition-out predictions for
the baseline and additive candidates, joins them to geometry/material metadata,
and summarizes recurring errors against job characteristics. Research-only.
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
    cross_validate as cross_validate_additive,
)

ALPHA = 1.0
MODEL_NAMES = ("existing_baseline", "additive_cut_vector_condition")


def _number(row, key):
    try:
        value = float(row.get(key, ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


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
    denom = math.sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
    return sum(a * b for a, b in zip(dx, dy)) / denom if denom else None


def _spearman(x, y):
    if len(x) < 3:
        return None
    return _pearson(_rank(x), _rank(y))


def _baseline_predictions(rows, method):
    if method == "leave_one_job_out":
        folds = [(rows[:i] + rows[i + 1:], [rows[i]])
                 for i in range(len(rows))]
    elif method == "leave_one_condition_out":
        conditions = sorted({(r["machine"], r["jct_condition"]) for r in rows})
        folds = []
        for condition in conditions:
            held = [r for r in rows
                    if (r["machine"], r["jct_condition"]) == condition]
            training = [r for r in rows if r not in held]
            if held and len(training) >= 7:
                folds.append((training, held))
    else:
        raise ValueError(f"Unknown validation method: {method}")

    predictions = []
    for training, held_rows in folds:
        model = fit_baseline(training, alpha=ALPHA)
        for row in held_rows:
            actual = float(row["actual_runtime_seconds"])
            predicted = predict_baseline(model, row)
            predictions.append({
                "validation": method,
                "model": "existing_baseline",
                "file": row.get("file", ""),
                "machine": row["machine"],
                "jct_condition": row["jct_condition"],
                "actual_s": actual,
                "predicted_s": predicted,
                "error_s": predicted - actual,
            })
    return predictions


def _feature_record(row):
    cut = _number(row, "cut_length_mm") or 0.0
    vector = _number(row, "vector_length_mm") or 0.0
    segments = _number(row, "total_segment_count") or 0.0
    lines = _number(row, "line_segment_count")
    cubics = _number(row, "cubic_segment_count")
    total = cut + vector
    density = segments / (total / 1000.0) if total > 0 else None
    cubic_fraction = cubics / segments if cubics is not None and segments > 0 else None
    material = str(row.get("material_code", "")).strip() or "unknown"
    thickness = _number(row, "material_thickness_mm")
    return {
        "file": row.get("file", ""),
        "machine": row["machine"],
        "jct_condition": row["jct_condition"],
        "actual_s": float(row["actual_runtime_seconds"]),
        "cut_length_km": cut / 1_000_000.0,
        "vector_length_km": vector / 1_000_000.0,
        "total_operation_km": total / 1_000_000.0,
        "vector_to_cut_length_ratio": vector / cut if cut > 0 else None,
        "total_segment_count": segments,
        "segments_per_total_km": density,
        "line_segment_count": lines,
        "cubic_segment_count": cubics,
        "cubic_segment_fraction": cubic_fraction,
        "material_code": material,
        "material_thickness_mm": thickness,
        "material_thickness_group": (
            f"{material}_{thickness:g}mm" if thickness is not None else material
        ),
    }


def _correlation_summary(records, error_key):
    features = (
        "actual_s", "cut_length_km", "vector_length_km",
        "vector_to_cut_length_ratio", "total_operation_km",
        "total_segment_count", "segments_per_total_km",
        "cubic_segment_fraction", "material_thickness_mm",
    )
    result = {}
    for feature in features:
        pairs = [(r.get(feature), r.get(error_key)) for r in records]
        pairs = [(float(x), float(y)) for x, y in pairs
                 if x is not None and y is not None]
        result[feature] = {
            "n": len(pairs),
            "spearman": _spearman([p[0] for p in pairs], [p[1] for p in pairs]),
        }
    return result


def _group_summary(records, keys):
    groups = defaultdict(list)
    for row in records:
        groups[tuple(row.get(key) for key in keys)].append(row)
    result = []
    for values, items in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        errors = [abs(float(r["error_s"])) for r in items]
        result.append({
            **dict(zip(keys, values)),
            "n": len(items),
            "mae_s": sum(errors) / len(errors),
            "max_absolute_error_s": max(errors),
            "mean_signed_error_s": sum(float(r["error_s"]) for r in items) / len(items),
        })
    return result


def analyse(rows):
    by_file = {r.get("file", ""): _feature_record(r) for r in rows}
    all_predictions = []
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        all_predictions.extend(_baseline_predictions(rows, method))
        _, additive = cross_validate_additive(rows, alpha=ALPHA, method=method)
        for item in additive:
            all_predictions.append({
                "validation": method,
                "model": "additive_cut_vector_condition",
                **item,
                "error_s": item["predicted_s"] - item["actual_s"],
            })

    enriched = []
    for prediction in all_predictions:
        features = by_file.get(prediction["file"])
        if features is None:
            continue
        enriched.append({**features, **prediction,
                         "absolute_error_s": abs(prediction["error_s"]),
                         "absolute_percentage_error": (
                             abs(prediction["error_s"]) / prediction["actual_s"]
                             if prediction["actual_s"] else None
                         )})

    job_comparisons = []
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        grouped = defaultdict(dict)
        for item in enriched:
            if item["validation"] == method:
                grouped[item["file"]].update({item["model"]: item})
        for file, models in sorted(grouped.items()):
            base = models.get("existing_baseline")
            additive = models.get("additive_cut_vector_condition")
            if not base or not additive:
                continue
            feature = by_file[file]
            job_comparisons.append({
                **feature,
                "validation": method,
                "baseline_error_s": base["error_s"],
                "baseline_absolute_error_s": base["absolute_error_s"],
                "additive_error_s": additive["error_s"],
                "additive_absolute_error_s": additive["absolute_error_s"],
                "absolute_error_difference_additive_minus_baseline_s":
                    additive["absolute_error_s"] - base["absolute_error_s"],
                "both_models_absolute_error_over_5min": (
                    base["absolute_error_s"] > 300 and additive["absolute_error_s"] > 300
                ),
            })

    # Rank jobs by absolute error for each validation/model and identify overlap.
    difficult = []
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        maps = {
            model: {r["file"]: r for r in enriched
                    if r["validation"] == method and r["model"] == model}
            for model in MODEL_NAMES
        }
        files = sorted(set(maps[MODEL_NAMES[0]]) & set(maps[MODEL_NAMES[1]]))
        for file in files:
            base = maps[MODEL_NAMES[0]][file]
            additive = maps[MODEL_NAMES[1]][file]
            difficult.append({
                "file": file,
                "validation": method,
                "baseline_absolute_error_s": base["absolute_error_s"],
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
            key = f"{model}__{method}"
            summaries[key] = {
                "n": len(subset),
                "error_feature_spearman": _correlation_summary(
                    subset, "absolute_error_s"
                ),
                "by_condition": _group_summary(
                    subset, ["machine", "jct_condition"]
                ),
                "by_material_thickness": _group_summary(
                    subset, ["material_thickness_group"]
                ),
            }

    # Per-job feature values are repeated across model/validation; include a
    # compact source-level table separately for straightforward inspection.
    job_features = [by_file[file] for file in sorted(by_file)]
    return {
        "eligible_jobs": len(rows),
        "condition_counts": {
            f"{m} {c}": sum(r["machine"] == m and r["jct_condition"] == c for r in rows)
            for m, c in sorted({(r["machine"], r["jct_condition"]) for r in rows})
        },
        "alpha": ALPHA,
        "prediction_rows": enriched,
        "job_comparisons": job_comparisons,
        "difficult_jobs": difficult,
        "job_features": job_features,
        "summaries": summaries,
        "interpretation_limits": [
            "All prediction errors are based on cross-validation, not in-sample fitted values.",
            "Leave-one-condition-out scores are based on only three represented conditions; the 60W JcT OFF condition has two jobs.",
            "Material/thickness groups are sparse and confounded with geometry and machine condition; group differences are descriptive, not causal.",
            "Correlations use only 17 jobs and are exploratory; missing values are excluded feature by feature.",
            "Segment density and cubic fraction are derived geometry descriptors, not independently validated causal effects.",
            "All actual runtimes are complete machine-cycle durations, not laser-on time.",
            "No model selection, coefficient tuning, or production estimator change is performed.",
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
                    if k not in ("prediction_rows", "job_comparisons",
                                 "difficult_jobs", "job_features")}, indent=2) + "\n",
        encoding="utf-8",
    )
    outputs = (
        ("cross_validation_job_errors.csv", result["prediction_rows"]),
        ("model_comparison_by_job.csv", result["job_comparisons"]),
        ("difficult_jobs.csv", result["difficult_jobs"]),
        ("job_geometry_metadata.csv", result["job_features"]),
    )
    for filename, records in outputs:
        if not records:
            continue
        with (output_dir / filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=Path("data/machine_cycle_calibration/job_error_diagnostics"))
    args = parser.parse_args()
    result = run(args.batch_summary_csv, args.output_dir)
    print("JOB-LEVEL RUNTIME ERROR DIAGNOSTICS")
    print(f"Eligible vector-only jobs: {result['eligible_jobs']}")
    print("\nModel / validation / n / MAE s / RMSE s / bias s")
    for method in ("leave_one_job_out", "leave_one_condition_out"):
        for model in MODEL_NAMES:
            rows = [r for r in result["prediction_rows"]
                    if r["validation"] == method and r["model"] == model]
            errors = [r["error_s"] for r in rows]
            if not errors:
                continue
            mae = sum(abs(e) for e in errors) / len(errors)
            rmse = math.sqrt(sum(e * e for e in errors) / len(errors))
            bias = sum(errors) / len(errors)
            print(f"{model} / {method} / {len(rows)} / {mae:.1f} / "
                  f"{rmse:.1f} / {bias:.1f}")

    print("\nError-feature Spearman correlations (absolute error; exploratory)")
    for model in MODEL_NAMES:
        key = f"{model}__leave_one_job_out"
        print(f"{model}:")
        correlations = result["summaries"][key]["error_feature_spearman"]
        for feature, values in correlations.items():
            if values["spearman"] is not None:
                print(f"  {feature}: rho={values['spearman']:.3f} (n={values['n']})")

    print("\nLargest shared-error jobs (leave-one-job-out):")
    loo = [r for r in result["difficult_jobs"]
           if r["validation"] == "leave_one_job_out"
           and (r["both_models_over_300s"] or r["both_models_over_600s"])]
    for row in sorted(loo, key=lambda r: max(
        r["baseline_absolute_error_s"], r["additive_absolute_error_s"]), reverse=True):
        print(f"{row['file']} / baseline {row['baseline_absolute_error_s']:.0f}s / "
              f"additive {row['additive_absolute_error_s']:.0f}s")
    print(f"\nOutputs: {args.output_dir}")
    print("Descriptive diagnostics only; no model selected or production estimator changed.")


if __name__ == "__main__":
    main()
