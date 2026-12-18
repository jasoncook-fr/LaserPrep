#!/usr/bin/env python3
"""Compare research-only runtime models on time-v2 controlled vector tests.

The workbook holds path length constant at 20,000 mm, so this experiment cannot
estimate a path-length coefficient. It compares condition/speed baselines with
segment-count and spline-composition terms for complete machine-cycle seconds.

Primary results exclude the two explicitly flagged repeated 907-second records.
A sensitivity run includes them. Filled-engraving rows are never included.
No production estimator or coefficients are modified.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/cut_time_calibration/controlled_tests_master.csv"
DEFAULT_OUTPUT = (
    ROOT / "data/cut_time_calibration/experimental_estimation/"
    "controlled_model_comparison_time_v2"
)
SOURCE = "time-v2.xlsx"
FLAGGED = {"CAL-0087", "CAL-0127"}
CONDITIONS = (("60W", "JcT ON"), ("60W", "JcT OFF"),
              ("100W", "JcT ON"), ("100W", "JcT OFF"))
SPEEDS = (10.0, 20.0, 50.0, 100.0)
ALPHA = 1.0


def parse_geometry(value):
    result = {}
    for part in (value or "").split(";"):
        if "=" in part:
            key, val = part.strip().split("=", 1)
            result[key.strip()] = val.strip()
    return result


def number(value, suffix=""):
    text = str(value or "").strip()
    if suffix and text.endswith(suffix):
        text = text[:-len(suffix)].strip()
    try:
        result = float(text)
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def load_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        raw = list(csv.DictReader(handle))
    rows, errors = [], []
    for source_row in raw:
        if source_row.get("source") != SOURCE:
            continue
        if source_row.get("measurement_type") != "vector cut":
            continue
        geometry = parse_geometry(source_row.get("geometry", ""))
        row = dict(source_row)
        row["actual_s"] = number(source_row.get("actual_time_seconds"))
        row["path_mm"] = number(geometry.get("path", ""), "mm")
        row["spline_fraction"] = number(geometry.get("spline", ""))
        row["segment_count"] = number(geometry.get("segments", ""))
        row["speed_percent"] = number(geometry.get("speed", ""), "%")
        row["condition"] = (row.get("machine"), row.get("optimization"))
        row["flagged"] = row.get("record_id") in FLAGGED
        if (row["actual_s"] is None or row["actual_s"] <= 0 or
                row["path_mm"] is None or row["spline_fraction"] is None or
                row["segment_count"] is None or row["speed_percent"] is None or
                row["condition"] not in CONDITIONS):
            errors.append(f"{row.get('record_id')}: missing/invalid required field")
            continue
        rows.append(row)
    return rows, errors


def feature_names(model):
    names = ["intercept"]
    names += [f"condition={m}|{j}" for m, j in CONDITIONS[1:]]
    names += [f"speed={s:g}%" for s in SPEEDS[1:]]
    if model in ("B_segment_count", "C_segment_plus_spline_condition"):
        names += ["segment_count_400_unit"]
    if model == "C_segment_plus_spline_condition":
        names += ["spline_fraction"]
        names += [f"spline_x_condition={m}|{j}" for m, j in CONDITIONS[1:]]
    return names


def raw_features(row, model):
    values = [1.0]
    values += [1.0 if row["condition"] == condition else 0.0
               for condition in CONDITIONS[1:]]
    values += [1.0 if row["speed_percent"] == speed else 0.0
               for speed in SPEEDS[1:]]
    if model in ("B_segment_count", "C_segment_plus_spline_condition"):
        values += [(row["segment_count"] - 400.0) / 400.0]
    if model == "C_segment_plus_spline_condition":
        spline = row["spline_fraction"]
        values += [spline]
        values += [spline if row["condition"] == condition else 0.0
                   for condition in CONDITIONS[1:]]
    return values


def solve(matrix, vector):
    augmented = [list(map(float, r)) + [float(y)]
                 for r, y in zip(matrix, vector)]
    n = len(augmented)
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(augmented[r][col]))
        if abs(augmented[pivot][col]) < 1e-12:
            raise ValueError("Singular regression system")
        augmented[col], augmented[pivot] = augmented[pivot], augmented[col]
        scale = augmented[col][col]
        augmented[col] = [v / scale for v in augmented[col]]
        for r in range(n):
            if r == col:
                continue
            factor = augmented[r][col]
            if factor:
                augmented[r] = [a - factor*b for a, b in
                                zip(augmented[r], augmented[col])]
    return [augmented[i][-1] for i in range(n)]


def fit(rows, model):
    matrix = [raw_features(row, model) for row in rows]
    targets = [row["actual_s"] for row in rows]
    width = len(matrix[0])
    means, scales = [0.0]*width, [1.0]*width
    for j in range(1, width):
        column = [r[j] for r in matrix]
        means[j] = sum(column) / len(column)
        variance = sum((v-means[j])**2 for v in column) / len(column)
        scales[j] = math.sqrt(variance) or 1.0
    design = [[1.0] + [(r[j]-means[j])/scales[j]
                       for j in range(1, width)] for r in matrix]
    gram = [[sum(r[i]*r[j] for r in design) for j in range(width)]
            for i in range(width)]
    for j in range(1, width):
        gram[j][j] += ALPHA
    rhs = [sum(r[j]*y for r, y in zip(design, targets))
           for j in range(width)]
    coefficients = solve(gram, rhs)
    return {"model": model, "means": means, "scales": scales,
            "coefficients": coefficients, "feature_names": feature_names(model)}


def predict(fitted, row):
    raw = raw_features(row, fitted["model"])
    value = fitted["coefficients"][0]
    for j in range(1, len(raw)):
        value += fitted["coefficients"][j] * (
            (raw[j]-fitted["means"][j]) / fitted["scales"][j])
    return max(0.0, value)


def metrics(predictions):
    errors = [p["predicted_s"]-p["actual_s"] for p in predictions]
    absolute = sorted(abs(e) for e in errors)
    if not errors:
        return {"n": 0, "mae_s": None, "rmse_s": None, "bias_s": None}
    return {
        "n": len(errors),
        "mae_s": sum(absolute)/len(absolute),
        "rmse_s": math.sqrt(sum(e*e for e in errors)/len(errors)),
        "bias_s": sum(errors)/len(errors),
        "median_absolute_error_s": (
            absolute[len(absolute)//2] if len(absolute)%2 else
            (absolute[len(absolute)//2-1]+absolute[len(absolute)//2])/2),
    }


def folds(rows, method):
    if method == "leave_one_geometry_configuration_out":
        groups = sorted({(r["segment_count"], r["spline_fraction"]) for r in rows})
        return [(f"segments={seg:g};spline={spl:g}",
                 [r for r in rows if (r["segment_count"], r["spline_fraction"]) == (seg, spl)],
                 [r for r in rows if (r["segment_count"], r["spline_fraction"]) != (seg, spl)])
                for seg, spl in groups]
    if method == "leave_one_spline_fraction_out":
        groups = sorted({r["spline_fraction"] for r in rows})
        return [(f"spline={spl:g}",
                 [r for r in rows if r["spline_fraction"] == spl],
                 [r for r in rows if r["spline_fraction"] != spl])
                for spl in groups]
    raise ValueError(method)


def cross_validate(rows, model, method):
    predictions, fold_counts = [], []
    for group, held, training in folds(rows, method):
        if len(training) < 12 or not held:
            continue
        fitted = fit(training, model)
        fold_counts.append({"held_out_group": group, "train_n": len(training),
                            "test_n": len(held)})
        for row in held:
            predictions.append({
                "record_id": row["record_id"], "model": model,
                "validation": method, "held_out_group": group,
                "machine": row["machine"], "jct": row["optimization"],
                "speed_percent": row["speed_percent"],
                "segment_count": row["segment_count"],
                "spline_fraction": row["spline_fraction"],
                "actual_s": row["actual_s"],
                "predicted_s": predict(fitted, row),
            })
    return predictions, fold_counts


def write_csv(path, rows):
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(input_path, output_dir):
    rows, errors = load_rows(input_path)
    if len(rows) < 30:
        raise ValueError(f"Only {len(rows)} usable vector observations")
    clean = [r for r in rows if not r["flagged"]]
    model_names = ("A_condition_speed", "B_segment_count",
                   "C_segment_plus_spline_condition")
    methods = ("leave_one_geometry_configuration_out",
               "leave_one_spline_fraction_out")
    all_predictions, summaries, fold_manifest = [], [], []
    for sensitivity, dataset in (("primary_flagged_excluded", clean),
                                 ("sensitivity_all_rows", rows)):
        for method in methods:
            for model in model_names:
                preds, fold_info = cross_validate(dataset, model, method)
                all_predictions.extend([{**p, "dataset": sensitivity} for p in preds])
                summaries.append({
                    "dataset": sensitivity, "validation": method, "model": model,
                    **metrics(preds),
                })
                if model == model_names[0]:
                    fold_manifest.extend([{"dataset": sensitivity,
                                           "validation": method, **f}
                                          for f in fold_info])
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "model_predictions.csv", all_predictions)
    write_csv(output_dir / "model_comparison_metrics.csv", summaries)
    write_csv(output_dir / "validation_folds.csv", fold_manifest)

    full_fits = {}
    for model in model_names:
        fitted = fit(clean, model)
        full_fits[model] = {
            "feature_names": fitted["feature_names"],
            "standardized_coefficients": fitted["coefficients"],
            "training_observations": len(clean),
            "not_for_production": True,
        }
    (output_dir / "full_data_model_parameters.json").write_text(
        json.dumps(full_fits, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# time-v2 controlled vector model comparison", "",
        "Research-only comparison. No production estimator or coefficients changed.", "",
        "## Scope and limits", "",
        f"- Source vector observations: {len(rows)}",
        f"- Primary modelling observations after excluding flagged records: {len(clean)}",
        f"- Explicitly flagged and retained for sensitivity only: {', '.join(sorted(FLAGGED))}",
        f"- Filled-engraving observations excluded from this analysis.",
        f"- Path length is constant at {rows[0]['path_mm']:g} mm in this workbook.",
        "- Therefore this dataset cannot estimate a path-length coefficient or validate",
        "  scaling to different path lengths. Models estimate complete-cycle time only",
        "  within this fixed-length controlled-test design.",
        "- Speed is represented categorically; no linear speed multiplier is assumed.",
        "- Ridge alpha is fixed at 1.0; no hyperparameter search is performed.",
        "- The two flagged records are excluded from primary fitting and included only",
        "  in the explicitly labelled sensitivity analysis.", "",
        "## Candidate models", "",
        "- A: machine/JcT condition + categorical speed.",
        "- B: A + segment-count contribution.",
        "- C: B + spline fraction and spline-by-machine/JcT interactions.",
        "",
        "## Validation", "",
        "- Geometry-configuration holdout: all observations for one segment-count ×",
        "  spline-fraction configuration are held out together.",
        "- Spline-fraction holdout: all observations at one spline fraction are held",
        "  out together; this is a harder extrapolation/interpolation stress test.",
        "- Identical validation folds are used for all three models within each dataset.",
        "- These are controlled geometry configurations, not independent production SVGs.",
        "",
        "## Results", "",
        "| Dataset | Validation | Model | n | MAE (s) | RMSE (s) | Bias (s) |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for s in summaries:
        lines.append(
            f"| {s['dataset']} | {s['validation']} | {s['model']} | {s['n']} | "
            f"{s['mae_s']:.2f} | {s['rmse_s']:.2f} | {s['bias_s']:.2f} |")
    lines += [
        "", "## Interpretation cautions", "",
        "- Prefer a simpler model unless added features improve both validation",
        "  schemes consistently and do not depend on the flagged records.",
        "- A held-out spline fraction tests extrapolation from the remaining fractions;",
        "  it should not be read as a random-sample estimate of production accuracy.",
        "- No model here has been validated on varied path lengths or real production",
        "  SVG jobs. Do not transfer these parameters into the booking estimator.",
        "- Full-data parameters are descriptive research outputs only.", "",
    ]
    if errors:
        lines += ["## Excluded rows with invalid fields", ""] + [f"- {e}" for e in errors] + [""]
    (output_dir / "analysis_report.md").write_text("\n".join(lines), encoding="utf-8")
    metrics_json = {
        "source_vector_observations": len(rows),
        "primary_observations": len(clean),
        "flagged_ids": sorted(FLAGGED),
        "parse_errors": errors,
        "fixed_path_mm": sorted({r["path_mm"] for r in rows}),
        "models": list(model_names),
        "validation_methods": list(methods),
        "alpha": ALPHA,
        "results": summaries,
        "status": "research_only_no_production_changes",
    }
    (output_dir / "analysis_metrics.json").write_text(
        json.dumps(metrics_json, indent=2) + "\n", encoding="utf-8")
    return metrics_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run(args.input, args.output_dir)
    print("TIME-V2 CONTROLLED VECTOR MODEL COMPARISON")
    print(f"Source vector observations: {result['source_vector_observations']}")
    print(f"Primary observations: {result['primary_observations']}")
    print(f"Flagged sensitivity rows: {', '.join(result['flagged_ids'])}")
    print("Validation metrics:")
    for item in result["results"]:
        if item["dataset"] == "primary_flagged_excluded":
            print(f"  {item['validation']} / {item['model']}: "
                  f"n={item['n']}, MAE={item['mae_s']:.1f}s, "
                  f"RMSE={item['rmse_s']:.1f}s, bias={item['bias_s']:.1f}s")
    print(f"Outputs: {args.output_dir}")
    print("Research only; production estimator unchanged.")


if __name__ == "__main__":
    main()
