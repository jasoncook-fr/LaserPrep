"""Read-only consistency diagnostics for the provisional machine-cycle dataset."""
from __future__ import annotations
from collections import defaultdict
from itertools import combinations
from statistics import median

MATCH_FIELDS = ("operation_type", "machine_power_w", "jct", "point_count", "segment_count",
                "line_fraction", "spline_fraction", "nominal_distance_mm", "fill_area_mm2",
                "scan_direction")
COMPOSITION_OUTLIER_FIELDS = ("operation_type", "machine_power_w", "jct", "nominal_speed_pct",
                              "point_count", "segment_count", "nominal_distance_mm")

def _stable(value):
    return round(value, 8) if isinstance(value, float) else value

def _condition_key(row, fields):
    return tuple(_stable(row.get(field)) for field in fields)

def _source(row):
    return f"{row.get('source_sheet', '')}!{row.get('source_cell', '')}".strip("!")

def cross_speed_pairs(observations):
    """Pair measurements that differ only by nominal speed."""
    groups = defaultdict(list)
    for row in observations:
        if row.get("duration_s") is None or str(row.get("test_series", "")).startswith("bad_distance"):
            continue
        groups[_condition_key(row, MATCH_FIELDS)].append(row)
    pairs = []
    for key, rows in groups.items():
        for left, right in combinations(rows, 2):
            if left.get("nominal_speed_pct") is None or right.get("nominal_speed_pct") is None:
                continue
            if left["nominal_speed_pct"] == right["nominal_speed_pct"]:
                continue
            low, high = sorted((left, right), key=lambda r: r["nominal_speed_pct"])
            low_time, high_time = low["duration_s"], high["duration_s"]
            pairs.append({
                **dict(zip(MATCH_FIELDS, key)),
                "lower_speed_pct": low["nominal_speed_pct"],
                "lower_speed_duration_s": low_time,
                "lower_speed_source": _source(low),
                "higher_speed_pct": high["nominal_speed_pct"],
                "higher_speed_duration_s": high_time,
                "higher_speed_source": _source(high),
                "duration_delta_higher_minus_lower_s": high_time - low_time,
                "duration_ratio_higher_over_lower": high_time / low_time,
                "exact_same_duration": high_time == low_time,
            })
    return sorted(pairs, key=lambda r: (
        r["machine_power_w"] or 0, r["jct"] or "", r["point_count"] or 0,
        r["line_fraction"] if r["line_fraction"] is not None else -1,
        r["lower_speed_pct"] or 0))

def exact_cross_speed_matches(pairs):
    return [row for row in pairs if row["exact_same_duration"]]

def composition_outliers(observations, threshold=3.5, minimum_group_size=4):
    """Screen unusual durations across compositions; this is not a repeatability test."""
    groups = defaultdict(list)
    for row in observations:
        if row.get("duration_s") is None or row.get("operation_type") != "vector_cut_test":
            continue
        if str(row.get("test_series", "")).startswith("bad_distance"):
            continue
        groups[_condition_key(row, COMPOSITION_OUTLIER_FIELDS)].append(row)
    flagged = []
    for key, rows in groups.items():
        values = [float(row["duration_s"]) for row in rows]
        if len(values) < minimum_group_size:
            continue
        centre = median(values)
        mad = median([abs(value - centre) for value in values])
        if mad == 0:
            continue
        for row in rows:
            robust_z = 0.67448975 * (float(row["duration_s"]) - centre) / mad
            if abs(robust_z) >= threshold:
                flagged.append({
                    **dict(zip(COMPOSITION_OUTLIER_FIELDS, key)),
                    "line_fraction": row.get("line_fraction"),
                    "spline_fraction": row.get("spline_fraction"),
                    "duration_s": row["duration_s"],
                    "group_median_s": centre,
                    "group_mad_s": mad,
                    "robust_z": robust_z,
                    "screening_note": "cross-composition screening only; not a repeat-run anomaly test",
                    "source": _source(row),
                    "quality_flag": row.get("quality_flag", ""),
                })
    return sorted(flagged, key=lambda r: abs(r["robust_z"]), reverse=True)

def coverage_rows(observations, missing_conditions):
    """Summarize measured and unfilled composition slots by experimental setup."""
    counts = defaultdict(lambda: {"measured": [], "missing": []})
    fields = ("operation_type", "machine_power_w", "jct", "nominal_speed_pct",
              "point_count", "segment_count", "nominal_distance_mm")
    for status, rows in (("measured", observations), ("missing", missing_conditions)):
        for row in rows:
            if str(row.get("test_series", "")).startswith("bad_distance"):
                continue
            counts[_condition_key(row, fields)][status].append(row)
    result = []
    for key, bucket in counts.items():
        measured, missing = bucket["measured"], bucket["missing"]
        measured_compositions = sorted({(r.get("line_fraction"), r.get("spline_fraction")) for r in measured}, key=str)
        missing_compositions = sorted({(r.get("line_fraction"), r.get("spline_fraction")) for r in missing}, key=str)
        result.append({
            **dict(zip(fields, key)),
            "measured_rows": len(measured),
            "missing_rows": len(missing),
            "measured_compositions": ";".join(f"{a:g}/{b:g}" for a,b in measured_compositions if a is not None and b is not None),
            "missing_compositions": ";".join(f"{a:g}/{b:g}" for a,b in missing_compositions if a is not None and b is not None),
            "missing_source_cells": ";".join(_source(r) for r in missing),
        })
    return sorted(result, key=lambda r: (str(r["operation_type"]), r["machine_power_w"] or 0,
                                         r["nominal_speed_pct"] or 0, r["point_count"] or 0, str(r["jct"])))
