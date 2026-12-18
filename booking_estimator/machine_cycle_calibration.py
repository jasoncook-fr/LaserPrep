"""Read and summarize provisional complete-machine-cycle calibration data.

This module deliberately produces descriptive calibration summaries, not live
job-time predictions. All observed durations include the full machine cycle.
"""
from __future__ import annotations

import csv
import gzip
import json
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
        raise ValueError(f"Invalid numeric value: {value!r}") from None
    if not math.isfinite(result):
        raise ValueError(f"Non-finite numeric value: {value!r}")
    return result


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
            try:
                duration = _optional_float(row.get("duration_s"))
            except ValueError as exc:
                raise ValueError(
                    f"Invalid duration_s at CSV line {line_number}: {exc}"
                ) from exc
            if row.get("timing_scope") != "complete_machine_cycle":
                raise ValueError(f"Unexpected timing_scope at CSV line {line_number}")
            if duration is not None and duration <= 0:
                raise ValueError(f"duration_s must be positive at CSV line {line_number}")
            row["duration_s"] = duration
            for key in (
                "machine_power_w", "nominal_speed_pct", "point_count", "segment_count",
                "line_fraction", "spline_fraction", "nominal_distance_mm", "fill_area_mm2",
            ):
                try:
                    row[key] = _optional_float(row.get(key))
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid {key} at CSV line {line_number}: {exc}"
                    ) from exc
            records.append(row)
    return records


def load_speed_profiles(path):
    """Load material/color profile values without assuming their physical units."""
    profiles = []
    with _open_csv(path) as handle:
        for line_number, row in enumerate(csv.DictReader(handle), start=2):
            try:
                row["profile_speed_value"] = _optional_float(
                    row.get("profile_speed_value")
                )
            except ValueError as exc:
                raise ValueError(
                    f"Invalid profile_speed_value at CSV line {line_number}: {exc}"
                ) from exc
            profiles.append(row)
    return profiles


_NUMERIC_CONDITION_FIELDS = (
    "machine_power_w",
    "nominal_speed_pct",
    "point_count",
    "segment_count",
    "line_fraction",
    "spline_fraction",
    "nominal_distance_mm",
    "fill_area_mm2",
)


def load_missing_conditions(path):
    """Load planned conditions that have no measured duration."""
    records = []
    with _open_csv(path) as handle:
        reader = csv.DictReader(handle)
        required = {
            "source_sheet", "source_cell", "timing_scope",
            "test_series", "operation_type",
        }
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"Missing-condition CSV is missing required columns: {sorted(missing)}"
            )
        if "duration_s" in (reader.fieldnames or []):
            raise ValueError(
                "Missing-condition CSV must not contain a duration_s column"
            )

        for line_number, row in enumerate(reader, start=2):
            if row.get("timing_scope") != "complete_machine_cycle":
                raise ValueError(
                    f"Unexpected timing_scope in missing-condition CSV line {line_number}"
                )
            for key in _NUMERIC_CONDITION_FIELDS:
                if key in row:
                    try:
                        row[key] = _optional_float(row.get(key))
                    except ValueError as exc:
                        raise ValueError(
                            f"Invalid {key} in missing-condition CSV line "
                            f"{line_number}: {exc}"
                        ) from exc
            records.append(row)
    return records


def load_manifest(path):
    """Load and validate the provisional dataset manifest."""
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)

    accepted_statuses = {"provisional", "provisional_60w_only"}
    dataset_status = manifest.get("dataset_status")
    if dataset_status not in accepted_statuses:
        raise ValueError(
            f"Expected dataset_status to be one of {sorted(accepted_statuses)}"
        )
    if manifest.get("timing_scope") != "complete_machine_cycle":
        raise ValueError("Unexpected manifest timing_scope")

    count_fields = (
        "planned_condition_rows",
        "observation_rows",
        "measured_observations",
        "missing_observations",
        "material_color_profile_rows",
    )
    for key in count_fields:
        value = manifest.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(
                f"Manifest count {key!r} must be a non-negative integer"
            )

    if manifest["planned_condition_rows"] != (
        manifest["observation_rows"] + manifest["missing_observations"]
    ):
        raise ValueError(
            "planned_condition_rows must equal observation_rows "
            "+ missing_observations"
        )
    if manifest["measured_observations"] != manifest["observation_rows"]:
        raise ValueError(
            "measured_observations must equal observation_rows"
        )
    return manifest


def load_dataset(data_dir):
    """Load the provisional machine-cycle dataset and verify manifest counts.

    Missing conditions remain separate from measured observations. This loader
    performs data-integrity checks only; it does not create runtime predictions.
    """
    data_dir = Path(data_dir)
    manifest = load_manifest(data_dir / "dataset_manifest.json")
    observations = load_observations(
        data_dir / "machine_cycle_observations.csv.gz"
    )
    missing_conditions = load_missing_conditions(
        data_dir / "missing_conditions.csv.gz"
    )
    speed_profiles = load_speed_profiles(
        data_dir / "material_color_speed_profiles.csv.gz"
    )

    actual_counts = {
        "observation_rows": len(observations),
        "measured_observations": sum(
            row["duration_s"] is not None for row in observations
        ),
        "missing_observations": len(missing_conditions),
        "material_color_profile_rows": len(speed_profiles),
    }
    for key, actual in actual_counts.items():
        expected = manifest[key]
        if actual != expected:
            raise ValueError(
                f"Dataset count mismatch for {key}: "
                f"manifest={expected}, actual={actual}"
            )

    for line_number, row in enumerate(speed_profiles, start=2):
        if row.get("profile_speed_value") is not None and (
            row.get("profile_speed_unit") != "percent"
        ):
            raise ValueError(
                "Expected profile_speed_unit='percent' for populated profile "
                f"value at profile CSV line {line_number}"
            )

    return {
        "manifest": manifest,
        "observations": observations,
        "missing_conditions": missing_conditions,
        "speed_profiles": speed_profiles,
    }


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
