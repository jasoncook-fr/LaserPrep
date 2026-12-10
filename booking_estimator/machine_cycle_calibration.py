"""Read and summarize provisional complete-machine-cycle calibration data.

This module deliberately produces descriptive calibration summaries, not live
job-time predictions. All observed durations include the full machine cycle.
"""
from __future__ import annotations

import csv
import gzip
import math
from collections import defaultdict
from pathlib import Path
from statistics import median


def _open_csv(path):
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    return opener(path, "rt", newline="", encoding="utf-8-sig")


def _optional_float(value):
    if value in (None, ""):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def load_observations(path):
    """Load normalized observations; blank durations remain None, never zero."""
    records = []
    with _open_csv(path) as handle:
        reader = csv.DictReader(handle)
        required = {"timing_scope", "duration_s", "test_series", "operation_type"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(
                f"Observation CSV is missing required columns: "
                f"{sorted(required - set(reader.fieldnames or []))}"
            )
        for line_number, row in enumerate(reader, start=2):
            duration = _optional_float(row.get("duration_s"))
            if row.get("timing_scope") != "complete_machine_cycle":
                raise ValueError(f"Unexpected timing_scope at CSV line {line_number}")
            if duration is not None and duration <= 0:
                raise ValueError(f"duration_s must be positive at CSV line {line_number}")
            row["duration_s"] = duration
            for key in (
                "machine_power_w", "nominal_speed_pct", "point_count", "segment_count",
                "line_fraction", "spline_fraction", "nominal_distance_mm", "fill_area_mm2",
            ):
                row[key] = _optional_float(row.get(key))
            records.append(row)
    return records


def load_speed_profiles(path):
    """Load material/color profile values without assuming their physical units."""
    profiles = []
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            row["profile_speed_value"] = _optional_float(row.get("profile_speed_value"))
            profiles.append(row)
    return profiles


def summarize_observations(records, include_exploratory=False):
    """Group measured records by complete experimental condition.

    The confounded `bad_distance` series are excluded unless explicitly requested.
    """
    groups = defaultdict(list)
    for row in records:
        if row.get("duration_s") is None:
            continue
        if not include_exploratory and str(row.get("test_series", "")).startswith("bad_distance"):
            continue
        keys = (
            "operation_type", "machine_power_w", "jct", "nominal_speed_pct",
            "point_count", "segment_count", "line_fraction", "spline_fraction",
            "nominal_distance_mm", "fill_area_mm2", "scan_direction", "test_series",
        )
        key = tuple(row.get(name) for name in keys)
        groups[key].append(float(row["duration_s"]))
    summaries = []
    for key, values in groups.items():
        summaries.append({
            **dict(zip(keys, key)),
            "n": len(values),
            "mean_cycle_s": sum(values) / len(values),
            "median_cycle_s": median(values),
            "min_cycle_s": min(values),
            "max_cycle_s": max(values),
        })
    return sorted(
        summaries,
        key=lambda row: (
            str(row["operation_type"]), row["machine_power_w"] or 0,
            row["nominal_speed_pct"] or 0, row["point_count"] or 0,
            row["line_fraction"] if row["line_fraction"] is not None else -1,
        ),
    )


def _linear_fit(x_values, y_values):
    n = len(x_values)
    if n < 2 or len(set(x_values)) < 2:
        return None
    x_mean = sum(x_values) / n
    y_mean = sum(y_values) / n
    ss_x = sum((x - x_mean) ** 2 for x in x_values)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, y_values)) / ss_x
    intercept = y_mean - slope * x_mean
    ss_total = sum((y - y_mean) ** 2 for y in y_values)
    ss_residual = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(x_values, y_values))
    return {
        "slope_s_per_mm2": slope,
        "intercept_s": intercept,
        "r_squared": 1 - ss_residual / ss_total if ss_total else None,
        "n": n,
    }


def fit_fill_cycle_models(records):
    """Return descriptive area-vs-cycle-time fits for each machine/speed/scan.

    These are complete-cycle regressions, not laser-on rates. They are not
    promoted to operational estimator coefficients by this module.
    """
    groups = defaultdict(list)
    for row in records:
        if row.get("operation_type") != "filled_engraving" or row.get("duration_s") is None:
            continue
        key = (row.get("machine_power_w"), row.get("nominal_speed_pct"), row.get("scan_direction"))
        area = row.get("fill_area_mm2")
        if area is not None:
            groups[key].append((area, row["duration_s"]))
    results = []
    for (machine, speed, direction), observations in sorted(groups.items(), key=lambda item: str(item[0])):
        fit = _linear_fit(
            [item[0] for item in observations],
            [item[1] for item in observations],
        )
        if fit:
            results.append({
                "machine_power_w": machine,
                "nominal_speed_pct": speed,
                "scan_direction": direction,
                **fit,
                "timing_scope": "complete_machine_cycle",
                "interpretation": "descriptive complete-cycle fit only; includes travel and overhead",
            })
    return results
