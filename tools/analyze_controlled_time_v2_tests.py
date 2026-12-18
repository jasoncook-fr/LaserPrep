#!/usr/bin/env python3
"""Descriptive analysis of the time-v2 controlled tests.

Research-only: reads controlled_tests_master.csv and writes normalized observations,
matched-condition contrasts, grouped summaries and a Markdown report. It does not
fit or promote estimator coefficients and never changes source observations.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/cut_time_calibration/controlled_tests_master.csv"
DEFAULT_OUTPUT = (
    ROOT / "data/cut_time_calibration/experimental_estimation/"
    "controlled_test_analysis_time_v2"
)

# These two entries are the documented repeated 907-second observation. Keep
# both raw values in every output; exclude them only from speed-response contrasts.
SUSPECT_SPEED_ROWS = {"CAL-0087", "CAL-0127"}


def parse_geometry(value: str) -> dict[str, str]:
    parsed = {}
    for item in value.split(";"):
        if "=" not in item:
            continue
        key, val = item.strip().split("=", 1)
        parsed[key.strip()] = val.strip()
    return parsed


def load_observations(path: Path) -> tuple[list[dict], list[dict]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        source_rows = list(csv.DictReader(handle))

    selected = [row for row in source_rows if row.get("source") == "time-v2.xlsx"]
    normalized = []
    errors = []
    for row in selected:
        item = dict(row)
        try:
            item["actual_time_seconds"] = float(row["actual_time_seconds"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"{row.get('record_id', '<unknown>')}: invalid runtime")
            continue

        geometry = parse_geometry(row.get("geometry", ""))
        item["path_mm"] = _number(geometry.get("path", ""), "mm")
        item["line_fraction"] = _number(geometry.get("line", ""))
        item["spline_fraction"] = _number(geometry.get("spline", ""))
        item["segment_count"] = _number(geometry.get("segments", ""))
        item["speed_percent"] = _number(geometry.get("speed", ""), "%")
        item["scan_direction"] = row.get("optimization", "")
        item["quality_flag"] = (
            "suspect_repeated_907_seconds"
            if row.get("record_id") in SUSPECT_SPEED_ROWS else "unflagged"
        )
        normalized.append(item)

    return normalized, errors


def _number(value: str, suffix: str = ""):
    if value is None:
        return None
    text = str(value).strip()
    if suffix and text.endswith(suffix):
        text = text[:-len(suffix)].strip()
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _mean(values):
    return sum(values) / len(values) if values else None


def _write_csv(path: Path, rows: list[dict], fields: list[str] | None = None):
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _group_key(row, fields):
    return tuple(row.get(field) for field in fields)


def grouped_summary(vector_rows):
    fields = [
        "machine", "optimization", "speed_percent",
        "segment_count", "spline_fraction",
    ]
    groups = defaultdict(list)
    for row in vector_rows:
        groups[_group_key(row, fields)].append(row)

    result = []
    for key, rows in sorted(groups.items(), key=lambda pair: tuple(str(v) for v in pair[0])):
        times = [r["actual_time_seconds"] for r in rows]
        result.append({
            **dict(zip(fields, key)),
            "n": len(rows),
            "mean_seconds": _mean(times),
            "median_seconds": sorted(times)[len(times) // 2],
            "min_seconds": min(times),
            "max_seconds": max(times),
            "suspect_rows": sum(r["quality_flag"] != "unflagged" for r in rows),
            "record_ids": ";".join(r["record_id"] for r in rows),
        })
    return result


def matched_contrasts(vector_rows):
    """Calculate paired differences; do not impute absent factorial cells."""
    # Keep flagged observations in geometry/segment contrasts. Exclude them
    # only from speed-response comparisons, where the repeated value matters.
    usable = list(vector_rows)
    speed_usable = [r for r in usable if r["quality_flag"] == "unflagged"]

    def make_index(rows):
        result = {}
        for row in rows:
            key = (
                row["machine"], row["optimization"], row["speed_percent"],
                row["segment_count"], row["spline_fraction"],
            )
            result[key] = row
        return result

    index = make_index(usable)
    speed_index = make_index(speed_usable)
    contrasts = []

    # Spline-composition effect relative to all-line geometry.
    for row in usable:
        if row["spline_fraction"] in (None, 0):
            continue
        baseline_key = (
            row["machine"], row["optimization"], row["speed_percent"],
            row["segment_count"], 0.0,
        )
        baseline = index.get(baseline_key)
        if baseline is None:
            continue
        delta = row["actual_time_seconds"] - baseline["actual_time_seconds"]
        contrasts.append({
            "contrast": "spline_fraction_vs_all_lines",
            "machine": row["machine"],
            "jct": row["optimization"],
            "speed_percent": row["speed_percent"],
            "segment_count": row["segment_count"],
            "spline_fraction": row["spline_fraction"],
            "reference_record_id": baseline["record_id"],
            "record_id": row["record_id"],
            "reference_seconds": baseline["actual_time_seconds"],
            "observed_seconds": row["actual_time_seconds"],
            "delta_seconds": delta,
            "delta_percent": 100 * delta / baseline["actual_time_seconds"],
        })

    # Segment-count effect, matched on all other recorded factors.
    for row in usable:
        if row["segment_count"] != 800:
            continue
        baseline_key = (
            row["machine"], row["optimization"], row["speed_percent"],
            400.0, row["spline_fraction"],
        )
        baseline = index.get(baseline_key)
        if baseline is None:
            continue
        delta = row["actual_time_seconds"] - baseline["actual_time_seconds"]
        contrasts.append({
            "contrast": "800_vs_400_segments",
            "machine": row["machine"],
            "jct": row["optimization"],
            "speed_percent": row["speed_percent"],
            "segment_count": row["segment_count"],
            "spline_fraction": row["spline_fraction"],
            "reference_record_id": baseline["record_id"],
            "record_id": row["record_id"],
            "reference_seconds": baseline["actual_time_seconds"],
            "observed_seconds": row["actual_time_seconds"],
            "delta_seconds": delta,
            "delta_percent": 100 * delta / baseline["actual_time_seconds"],
        })

    # Speed response relative to 100%, matched on machine, JcT, segments and mix.
    for row in speed_usable:
        if row["speed_percent"] in (None, 100):
            continue
        baseline_key = (
            row["machine"], row["optimization"], 100.0,
            row["segment_count"], row["spline_fraction"],
        )
        baseline = speed_index.get(baseline_key)
        if baseline is None:
            continue
        delta = row["actual_time_seconds"] - baseline["actual_time_seconds"]
        contrasts.append({
            "contrast": "speed_vs_100_percent",
            "machine": row["machine"],
            "jct": row["optimization"],
            "speed_percent": row["speed_percent"],
            "segment_count": row["segment_count"],
            "spline_fraction": row["spline_fraction"],
            "reference_record_id": baseline["record_id"],
            "record_id": row["record_id"],
            "reference_seconds": baseline["actual_time_seconds"],
            "observed_seconds": row["actual_time_seconds"],
            "delta_seconds": delta,
            "delta_percent": 100 * delta / baseline["actual_time_seconds"],
        })

    return contrasts


def make_report(rows, vector_rows, fill_rows, errors, contrasts, summary):
    machines = sorted({r["machine"] for r in vector_rows})
    jct_values = sorted({r["optimization"] for r in vector_rows})
    speeds = sorted({r["speed_percent"] for r in vector_rows if r["speed_percent"] is not None})
    segments = sorted({r["segment_count"] for r in vector_rows if r["segment_count"] is not None})
    spline = sorted({r["spline_fraction"] for r in vector_rows if r["spline_fraction"] is not None})
    flagged = [r for r in vector_rows if r["quality_flag"] != "unflagged"]
    contrast_counts = defaultdict(int)
    for row in contrasts:
        contrast_counts[row["contrast"]] += 1

    lines = [
        "# time-v2 controlled-test analysis",
        "",
        "Research-only descriptive analysis. No estimator coefficients are fitted,",
        "selected or promoted by this script.",
        "",
        "## Source coverage",
        "",
        f"- Source workbook rows: {len(rows)}",
        f"- Vector-cut observations: {len(vector_rows)}",
        f"- Filled-engraving observations: {len(fill_rows)}",
        f"- Machines: {', '.join(machines)}",
        f"- JcT conditions: {', '.join(jct_values)}",
        f"- Speed settings represented: {', '.join(f'{v:g}%' for v in speeds)}",
        f"- Segment counts: {', '.join(f'{v:g}' for v in segments)}",
        f"- Spline fractions: {', '.join(f'{v:g}' for v in spline)}",
        f"- Rows with parsing/runtime errors: {len(errors)}",
        "",
        "All vector observations are complete machine-cycle times for the same",
        "nominal 20,000 mm path. They are not laser-on-only measurements.",
        "",
        "## Quality flags",
        "",
        f"- Explicitly flagged repeated 907-second observations: {len(flagged)}",
        "- Flagged rows remain in normalized observations and grouped summaries.",
        "- They are excluded only from matched speed-response contrasts.",
        "- No automatic statistical outlier deletion is performed.",
        "",
    ]
    if flagged:
        lines.extend(["| Record | Machine | JcT | Speed | Segments | Spline fraction | Seconds |",
                      "|---|---|---|---:|---:|---:|---:|"])
        for row in flagged:
            lines.append(
                f"| {row['record_id']} | {row['machine']} | {row['optimization']} | "
                f"{row['speed_percent']:g}% | {row['segment_count']:g} | "
                f"{row['spline_fraction']:g} | {row['actual_time_seconds']:g} |"
            )
        lines.append("")

    lines.extend([
        "## Matched contrasts generated",
        "",
        "| Contrast | Matched comparisons |",
        "|---|---:|",
    ])
    for key in ("spline_fraction_vs_all_lines", "800_vs_400_segments", "speed_vs_100_percent"):
        lines.append(f"| {key} | {contrast_counts[key]} |")
    lines.extend([
        "",
        "Each contrast compares observations with the same machine, JcT condition,",
        "speed, segment count and/or geometry mix as appropriate. Missing comparison",
        "cells are omitted rather than imputed. Read the CSV for individual pairs.",
        "",
        "## Interpretation limits",
        "",
        "- These are controlled tests, not real production SVG jobs.",
        "- The design is incomplete at 10% speed; not every factor combination exists.",
        "- One observation per design cell does not estimate repeatability/noise.",
        "- A matched contrast is descriptive and is not, by itself, a causal or",
        "  deployable calibration coefficient.",
        "- Filled-engraving observations are retained separately; this script does",
        "  not combine them with vector-cut runtimes.",
        "- The existing production estimator and its coefficients are untouched.",
        "",
    ])
    if errors:
        lines.extend(["## Parsing issues", ""])
        lines.extend(f"- {error}" for error in errors)
        lines.append("")
    return "\n".join(lines)


def run(input_path: Path, output_dir: Path):
    rows, errors = load_observations(input_path)
    vector_rows = [r for r in rows if r.get("measurement_type") == "vector cut"]
    fill_rows = [r for r in rows if r.get("measurement_type") == "filled engraving"]

    if not vector_rows:
        raise ValueError("No time-v2.xlsx vector-cut observations found.")

    output_dir.mkdir(parents=True, exist_ok=True)
    normalized_fields = [
        "record_id", "source", "test_group", "machine", "optimization",
        "measurement_type", "geometry", "path_mm", "line_fraction",
        "spline_fraction", "segment_count", "speed_percent",
        "actual_time_seconds", "measurement_units", "quality_flag", "notes",
    ]
    _write_csv(output_dir / "normalized_observations.csv", rows, normalized_fields)

    summary = grouped_summary(vector_rows)
    _write_csv(output_dir / "vector_grouped_summary.csv", summary)

    contrasts = matched_contrasts(vector_rows)
    _write_csv(output_dir / "matched_contrasts.csv", contrasts)

    report = make_report(rows, vector_rows, fill_rows, errors, contrasts, summary)
    (output_dir / "analysis_report.md").write_text(report, encoding="utf-8")

    metrics = {
        "source": str(input_path),
        "source_rows": len(rows),
        "vector_cut_observations": len(vector_rows),
        "filled_engraving_observations": len(fill_rows),
        "parse_errors": errors,
        "flagged_record_ids": [
            r["record_id"] for r in vector_rows
            if r["quality_flag"] != "unflagged"
        ],
        "grouped_cells": len(summary),
        "matched_contrasts": len(contrasts),
        "contrast_counts": {
            name: sum(r["contrast"] == name for r in contrasts)
            for name in (
                "spline_fraction_vs_all_lines",
                "800_vs_400_segments",
                "speed_vs_100_percent",
            )
        },
        "status": "descriptive_research_only_no_coefficients_fitted",
    }
    (output_dir / "analysis_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run(args.input, args.output_dir)

    print("TIME-V2 CONTROLLED-TEST ANALYSIS")
    print(f"Source observations: {result['source_rows']}")
    print(f"Vector-cut observations: {result['vector_cut_observations']}")
    print(f"Filled-engraving observations: {result['filled_engraving_observations']}")
    print(f"Grouped vector cells: {result['grouped_cells']}")
    print(f"Flagged rows: {', '.join(result['flagged_record_ids']) or 'none'}")
    print("Matched contrasts:")
    for name, count in result["contrast_counts"].items():
        print(f"  {name}: {count}")
    print(f"Outputs: {args.output_dir}")
    print("No estimator coefficients fitted; production estimator unchanged.")


if __name__ == "__main__":
    main()
