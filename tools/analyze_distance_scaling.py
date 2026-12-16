#!/usr/bin/env python3
"""Analyze controlled distance-scaling tests (complete machine-cycle time).

This is isolated experimental tooling. It does not import or modify production
runtime-estimator coefficients.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/machine_cycle_calibration/distance_scaling/observations.csv"
DEFAULT_OUTPUT = ROOT / "data/machine_cycle_calibration/distance_scaling/analysis"
REQUIRED = {
    "observation_id", "machine_power_w", "opt_condition", "nominal_speed_pct",
    "timing_scope", "duration_s", "target_path_length_mm",
    "measured_path_length_mm", "line_fraction", "spline_fraction",
    "point_count", "segment_count", "geometry_id", "repeat_index",
}
NUMERIC = (
    "machine_power_w", "nominal_speed_pct", "duration_s",
    "target_path_length_mm", "measured_path_length_mm", "line_fraction",
    "spline_fraction", "point_count", "segment_count", "repeat_index",
    "thickness_mm", "driver_power_pct", "driver_speed_value", "ppi",
)
GROUP_FIELDS = (
    "machine_power_w", "opt_condition", "nominal_speed_pct", "line_fraction",
    "spline_fraction", "point_count", "segment_count", "material",
    "thickness_mm", "driver_power_pct", "driver_speed_value", "ppi",
)


def _number(value, field, line, errors, required=False):
    if value in (None, ""):
        if required:
            errors.append(f"line {line}: {field} is required")
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        errors.append(f"line {line}: {field} must be numeric, got {value!r}")
        return None
    if not math.isfinite(result):
        errors.append(f"line {line}: {field} must be finite")
        return None
    return result


def load_and_validate(path):
    errors, records, seen_ids = [], [], set()
    with Path(path).open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing = REQUIRED - fields
        if missing:
            raise ValueError(f"CSV missing required columns: {', '.join(sorted(missing))}")
        for line, raw in enumerate(reader, start=2):
            # Ignore a completely blank row, but not a partially completed record.
            if not any((value or "").strip() for value in raw.values()):
                continue
            row = dict(raw)
            observation_id = (row.get("observation_id") or "").strip()
            if not observation_id:
                errors.append(f"line {line}: observation_id is required")
            elif observation_id in seen_ids:
                errors.append(f"line {line}: duplicate observation_id {observation_id!r}")
            else:
                seen_ids.add(observation_id)
            row["observation_id"] = observation_id
            if row.get("timing_scope") != "complete_machine_cycle":
                errors.append(f"line {line}: timing_scope must be 'complete_machine_cycle'")
            row["opt_condition"] = (row.get("opt_condition") or "").strip().upper()
            if row["opt_condition"] not in {"ON", "OFF"}:
                errors.append(f"line {line}: opt_condition must be ON or OFF")
            power = _number(row.get("machine_power_w"), "machine_power_w", line, errors, required=True)
            if power is not None and power not in {60.0, 100.0}:
                errors.append(f"line {line}: machine_power_w must be 60 or 100")
            if power is not None and row["opt_condition"] in {"ON", "OFF"}:
                condition = f"{int(power)}W_OPT_{row['opt_condition']}"
                if condition not in {"60W_OPT_ON", "60W_OPT_OFF", "100W_OPT_ON", "100W_OPT_OFF"}:
                    errors.append(f"line {line}: unsupported machine condition {condition}")
            for field in NUMERIC:
                row[field] = _number(
                    row.get(field), field, line, errors,
                    required=field in {
                        "machine_power_w", "nominal_speed_pct", "target_path_length_mm",
                        "measured_path_length_mm", "line_fraction", "spline_fraction",
                        "point_count", "segment_count", "repeat_index",
                    },
                )
            if row["duration_s"] is not None and row["duration_s"] <= 0:
                errors.append(f"line {line}: duration_s must be positive")
            for field in ("target_path_length_mm", "measured_path_length_mm"):
                if row[field] is not None and row[field] <= 0:
                    errors.append(f"line {line}: {field} must be positive")
            for field in ("point_count", "segment_count", "repeat_index"):
                if row[field] is not None and (row[field] <= 0 or not row[field].is_integer()):
                    errors.append(f"line {line}: {field} must be a positive integer")
            for field in ("line_fraction", "spline_fraction"):
                if row[field] is not None and not 0 <= row[field] <= 1:
                    errors.append(f"line {line}: {field} must be between 0 and 1")
            if row["line_fraction"] is not None and row["spline_fraction"] is not None:
                if abs(row["line_fraction"] + row["spline_fraction"] - 1.0) > 0.02:
                    errors.append(f"line {line}: line_fraction + spline_fraction must equal 1 (±0.02)")
            if not (row.get("geometry_id") or "").strip():
                errors.append(f"line {line}: geometry_id is required")
            # Keep incomplete/interrupted runs in the source records. A blank
            # duration is missing data, never a zero-second observation.
            records.append(row)
    if errors:
        raise ValueError("Observation validation failed:\n- " + "\n- ".join(errors))
    return records


def fit_proportional(xs, ys):
    denom = sum(x * x for x in xs)
    if len(xs) < 2 or denom == 0:
        return None
    slope = sum(x * y for x, y in zip(xs, ys)) / denom
    return {"intercept_s": 0.0, "slope_s_per_mm": slope}


def fit_affine(xs, ys):
    if len(xs) < 2 or len(set(xs)) < 2:
        return None
    xbar, ybar = sum(xs) / len(xs), sum(ys) / len(ys)
    ssx = sum((x - xbar) ** 2 for x in xs)
    slope = sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys)) / ssx
    return {"intercept_s": ybar - slope * xbar, "slope_s_per_mm": slope}


def _predict(model, x):
    return model["intercept_s"] + model["slope_s_per_mm"] * x


def _metrics(errors):
    if not errors:
        return {"n": 0, "mae_s": None, "rmse_s": None, "mean_error_s": None}
    return {
        "n": len(errors),
        "mae_s": sum(abs(e) for e in errors) / len(errors),
        "rmse_s": math.sqrt(sum(e * e for e in errors) / len(errors)),
        "mean_error_s": sum(errors) / len(errors),
    }


def analyze(records):
    groups = defaultdict(list)
    for row in records:
        if row.get("duration_s") is None:
            continue
        # Fractions originate in CSV floating-point values; normalize tiny
        # serialization differences so equivalent compositions stay together.
        key_values = []
        for field in GROUP_FIELDS:
            value = row.get(field)
            if field in {"line_fraction", "spline_fraction"} and value is not None:
                value = round(value, 4)
            key_values.append(value)
        key = tuple(key_values)
        groups[key].append(row)

    condition_rows, model_rows, prediction_rows = [], [], []
    for key, group in sorted(groups.items(), key=lambda item: str(item[0])):
        by_length = defaultdict(list)
        for row in group:
            by_length[row["measured_path_length_mm"]].append(row["duration_s"])
        lengths = sorted(by_length)
        means = [sum(by_length[x]) / len(by_length[x]) for x in lengths]
        condition_rows.append({
            **dict(zip(GROUP_FIELDS, key)),
            "n_observations": len(group),
            "n_distinct_lengths": len(lengths),
            "length_levels_mm": ";".join(f"{x:g}" for x in lengths),
            "mean_cycle_s_by_length": ";".join(f"{sum(by_length[x])/len(by_length[x]):.3f}" for x in lengths),
        })

        for model_name, fitter in (
            ("proportional", fit_proportional),
            ("affine", fit_affine),
        ):
            full_fit = fitter(lengths, means)
            errors = []
            if len(lengths) >= 3:
                for index, held_length in enumerate(lengths):
                    train_x = lengths[:index] + lengths[index + 1:]
                    train_y = means[:index] + means[index + 1:]
                    fold_fit = fitter(train_x, train_y)
                    if fold_fit is None:
                        continue
                    observed = means[index]
                    predicted = _predict(fold_fit, held_length)
                    error = predicted - observed
                    errors.append(error)
                    prediction_rows.append({
                        **dict(zip(GROUP_FIELDS, key)),
                        "model": model_name,
                        "held_out_length_mm": held_length,
                        "observed_mean_cycle_s": observed,
                        "predicted_cycle_s": predicted,
                        "error_s": error,
                        "n_repeats_at_held_out_length": len(by_length[held_length]),
                    })
            metrics = _metrics(errors)
            model_rows.append({
                **dict(zip(GROUP_FIELDS, key)),
                "model": model_name,
                "n_observations": len(group),
                "n_distinct_lengths": len(lengths),
                "fit_intercept_s": full_fit["intercept_s"] if full_fit else None,
                "fit_slope_s_per_mm": full_fit["slope_s_per_mm"] if full_fit else None,
                "held_out_length_levels_scored": metrics["n"],
                "leave_one_length_out_mae_s": metrics["mae_s"],
                "leave_one_length_out_rmse_s": metrics["rmse_s"],
                "leave_one_length_out_mean_error_s": metrics["mean_error_s"],
                "validation_status": (
                    "scored" if metrics["n"] == len(lengths) and len(lengths) >= 3
                    else "insufficient_distinct_lengths_for_validation"
                ),
            })
    return condition_rows, model_rows, prediction_rows


def _write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        if fields:
            writer.writeheader()
            writer.writerows(rows)


def write_report(path, records, condition_rows, model_rows):
    lines = [
        "# Distance-scaling analysis", "",
        "**Experimental only. No production estimator coefficients are changed.**", "",
        f"- Valid measured runs: {len(records)}",
        f"- Matched condition groups: {len(condition_rows)}",
        "- Response: complete machine-cycle duration, including laser processing, head travel, machine movements and overhead.",
        "- Predictor: measured vector path length from the final geometry.",
        "- Driver power, driver speed value and PPI are explicit settings; nominal_speed_pct is a separate calibration label.",\n        "- Driver power, driver speed value and PPI are explicit settings; nominal_speed_pct is a separate calibration label.",\n        "- Material and thickness are recorded separately from machine condition.",\n        "- Driver power, driver speed value and PPI are explicit profile fields; nominal_speed_pct is a separate calibration label and must not be interpreted as the proprietary driver speed.",
        "- Models: proportional (through origin) and affine (fitted intercept plus linear length term).",
        "- Supported machine conditions: 60W_OPT_ON, 60W_OPT_OFF, 100W_OPT_ON, 100W_OPT_OFF (OPT_ON means Vector Optimization and JcT are both ON; OPT_OFF means both are OFF).",
        "- Validation: leave one entire measured path-length level out; repeated runs at a level are averaged before fitting.",
        "",
        "The affine intercept is a fitted aggregate component, not a separately measured overhead. Neither model represents physical laser-on speed.",
        "",
        "## Condition coverage", "",
        "| Condition group | Runs | Distinct measured lengths |",
        "|---:|---:|---:|",
    ]
    for index, row in enumerate(condition_rows, start=1):
        lines.append(f"| {index} | {row['n_observations']} | {row['n_distinct_lengths']} |")
    lines += [
        "", "## Model validation", "",
        "| Group | Model | Length levels scored | MAE (s) | RMSE (s) | Status |",
        "|---:|---|---:|---:|---:|---|",
    ]
    for index, row in enumerate(model_rows, start=1):
        mae = "n/a" if row["leave_one_length_out_mae_s"] is None else f"{row['leave_one_length_out_mae_s']:.2f}"
        rmse = "n/a" if row["leave_one_length_out_rmse_s"] is None else f"{row['leave_one_length_out_rmse_s']:.2f}"
        lines.append(
            f"| {index} | {row['model']} | {row['held_out_length_levels_scored']} | {mae} | {rmse} | {row['validation_status']} |"
        )
    if not records:
        lines += ["", "No measured observations are present yet. Add runs to observations.csv using the template."]
    lines += [
        "", "## Interpretation", "",
        "- Compare models only within the same recorded machine power, OPT condition, nominal speed label, composition, point/segment count, material, thickness, driver power, driver speed value and PPI.",
        "- A group with fewer than three distinct measured lengths cannot receive leave-one-length-level-out scores.",
        "- Three length levels support only a first comparison of these two simple models; no nonlinear model is fitted.",
        "- Results apply only to the tested conditions and length range. Do not extrapolate to untested settings or geometry complexity.",
        "- A change in point_count or segment_count creates a separate condition group rather than being pooled.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"Input CSV not found: {args.input}")
    try:
        records = load_and_validate(args.input)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    measured_records = [row for row in records if row.get("duration_s") is not None]
    condition_rows, model_rows, prediction_rows = analyze(records)
    _write_csv(args.output_dir / "condition_summary.csv", condition_rows)
    _write_csv(args.output_dir / "model_comparison.csv", model_rows)
    _write_csv(args.output_dir / "held_out_length_predictions.csv", prediction_rows)
    write_report(args.output_dir / "validation_report.md", records, condition_rows, model_rows)
    print(f"Valid measured runs: {len(measured_records)}")
    print(f"Retained incomplete/unmeasured rows: {len(records) - len(measured_records)}")
    print(f"Matched condition groups: {len(condition_rows)}")
    print(f"Outputs: {args.output_dir}")


if __name__ == "__main__":
    main()
