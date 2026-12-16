#!/usr/bin/env python3
"""Measure the matched 800/400 vs 1600/800 geometry-density effect.

Uses only controlled same-distance vector-cut observations at 20,000 mm and
100% nominal speed. Durations are complete machine-cycle times. This is a
descriptive experiment, not a physical laser-on speed or production model.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.machine_cycle_calibration import load_observations

CORRECTED_FLAG = "user_confirmed_correction"
REFERENCE_DISTANCE_MM = 20_000.0
NOMINAL_SPEED_PCT = 100.0
POINT_SEGMENT_PAIRS = {(800, 400), (1600, 800)}


def select_observations(records):
    selected = []
    for row in records:
        if row.get("duration_s") is None:
            continue
        if not str(row.get("test_series", "")).startswith("same_distance_"):
            continue
        if row.get("operation_type") != "vector_cut_test":
            continue
        if row.get("nominal_distance_mm") is None or abs(row["nominal_distance_mm"] - REFERENCE_DISTANCE_MM) > 0.1:
            continue
        if row.get("nominal_speed_pct") != NOMINAL_SPEED_PCT:
            continue
        if (row.get("point_count"), row.get("segment_count")) not in POINT_SEGMENT_PAIRS:
            continue
        selected.append(row)
    return selected


def _pair_key(row):
    return (
        row.get("machine_power_w"),
        row.get("jct"),
        row.get("nominal_speed_pct"),
        row.get("line_fraction"),
        row.get("spline_fraction"),
        row.get("nominal_distance_mm"),
    )


def build_pairs(records):
    selected = select_observations(records)
    grouped = defaultdict(dict)
    for row in selected:
        points = int(row["point_count"])
        if points in grouped[_pair_key(row)]:
            raise ValueError(f"Duplicate observation for matched condition {_pair_key(row)} at {points} points")
        grouped[_pair_key(row)][points] = row

    pairs = []
    incomplete = []
    for key, by_points in sorted(grouped.items(), key=lambda item: tuple(str(v) for v in item[0])):
        if not {800, 1600}.issubset(by_points):
            incomplete.append({"pair_key": list(key), "available_point_counts": sorted(by_points)})
            continue
        low, high = by_points[800], by_points[1600]
        low_s, high_s = float(low["duration_s"]), float(high["duration_s"])
        corrected = (
            low.get("quality_flag") == CORRECTED_FLAG
            or high.get("quality_flag") == CORRECTED_FLAG
        )
        pairs.append({
            "machine_power_w": key[0],
            "jct": key[1],
            "nominal_speed_pct": key[2],
            "line_fraction": key[3],
            "spline_fraction": key[4],
            "nominal_distance_mm": key[5],
            "duration_800pt_400seg_s": low_s,
            "duration_1600pt_800seg_s": high_s,
            "delta_s": high_s - low_s,
            "ratio": high_s / low_s if low_s else None,
            "change_pct": (high_s / low_s - 1.0) * 100.0 if low_s else None,
            "corrected_pair": corrected,
            "800pt_quality_flag": low.get("quality_flag", ""),
            "1600pt_quality_flag": high.get("quality_flag", ""),
        })
    return selected, pairs, incomplete


def summarize(pairs):
    groups = defaultdict(list)
    for row in pairs:
        groups[(row["machine_power_w"], row["jct"], row["line_fraction"], row["spline_fraction"])].append(row)
    summaries = []
    for key, rows in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        changes = [r["change_pct"] for r in rows if r["change_pct"] is not None]
        ratios = [r["ratio"] for r in rows if r["ratio"] is not None]
        deltas = [r["delta_s"] for r in rows]
        summaries.append({
            "machine_power_w": key[0], "jct": key[1],
            "line_fraction": key[2], "spline_fraction": key[3],
            "n_pairs": len(rows),
            "corrected_pairs": sum(r["corrected_pair"] for r in rows),
            "mean_change_pct": mean(changes) if changes else None,
            "median_change_pct": median(changes) if changes else None,
            "min_change_pct": min(changes) if changes else None,
            "max_change_pct": max(changes) if changes else None,
            "mean_ratio": mean(ratios) if ratios else None,
            "mean_delta_s": mean(deltas) if deltas else None,
        })
    return summaries


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _fmt(value, digits=1):
    return "n/a" if value is None else f"{value:.{digits}f}"


def write_report(path, selected, pairs, incomplete, all_summary, sensitivity_summary):
    corrected = sum(r["corrected_pair"] for r in pairs)
    lines = [
        "# Experimental geometry-density (point/segment-count) effect",
        "",
        "**Status: descriptive calibration analysis only.** No production estimator coefficients or runtime pathways are changed.",
        "",
        "## Scope",
        "",
        "- Controlled same-distance vector-cut observations only.",
        "- Nominal distance: 20,000 mm; nominal speed label: 100%.",
        "- Matched comparison: 800 points / 400 segments versus 1,600 points / 800 segments.",
        "- Machine conditions remain separate: 60W/100W × OPT_ON/OPT_OFF (Vector Optimization and JcT paired).",
        "- Durations are complete machine-cycle times, including laser processing, head travel, machine movements and other overhead.",
        "",
        "Because point count and segment count double together, this analysis measures their combined geometry-density effect. It cannot isolate point count from segment count.",
        "",
        "## Selection and matching",
        "",
        f"- Selected measured observations: **{len(selected)}**",
        f"- Complete matched pairs: **{len(pairs)}**",
        f"- Incomplete pairs: **{len(incomplete)}**",
        f"- Matched pairs containing the user-confirmed 1,625 s correction: **{corrected}**",
        "",
        "## Matched results (including all measured observations)",
        "",
        "| Machine | OPT/JcT | Line fraction | Spline fraction | Pairs | Mean change | Median change | Range | Mean duration delta |",
        "|---:|:---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in all_summary:
        lines.append(
            f"| {r['machine_power_w']}W | {r['jct']} | {r['line_fraction']:.2f} | {r['spline_fraction']:.2f} | "
            f"{r['n_pairs']} | {_fmt(r['mean_change_pct'])}% | {_fmt(r['median_change_pct'])}% | "
            f"{_fmt(r['min_change_pct'])} to {_fmt(r['max_change_pct'])}% | {_fmt(r['mean_delta_s'])} s |"
        )
    lines += [
        "",
        "## Sensitivity (excluding any pair containing the corrected observation)",
        "",
        "| Machine | OPT/JcT | Line fraction | Spline fraction | Pairs | Mean change | Median change |",
        "|---:|:---:|---:|---:|---:|---:|---:|",
    ]
    for r in sensitivity_summary:
        lines.append(
            f"| {r['machine_power_w']}W | {r['jct']} | {r['line_fraction']:.2f} | {r['spline_fraction']:.2f} | "
            f"{r['n_pairs']} | {_fmt(r['mean_change_pct'])}% | {_fmt(r['median_change_pct'])}% |"
        )
    lines += [
        "",
        "## Interpretation limits",
        "",
        "- These are matched comparisons of complete machine-cycle durations, not laser-on measurements.",
        "- Point count and segment count are perfectly coupled in this dataset (800/400 versus 1,600/800).",
        "- A pair compares two separately measured conditions; it does not identify which internal machine process causes any difference.",
        "- Each composition/condition cell has limited observations. Treat large or inconsistent effects as diagnostic signals, not stable coefficients.",
        "- The 1,625 s user-confirmed correction is retained in the primary results and excluded only in the explicit sensitivity analysis.",
        "- The four machine conditions must not be pooled as though Vector Optimization and JcT varied independently.",
        "- Material/thickness metadata are not attached to every workbook observation.",
        "- No arbitrary-job point-count scaling law is inferred, and no production estimator coefficients are changed.",
        "",
        "## Outputs",
        "",
        "- matched_pairs.csv: every matched 800/400 versus 1,600/800 comparison.",
        "- condition_composition_summary.csv: per-machine-condition and composition summaries.",
        "- sensitivity_without_corrected_pair.csv: same summaries excluding the corrected pair.",
        "- analysis_report.md and metrics.json: scope, selection and caveats.",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def analyze(records):
    selected, pairs, incomplete = build_pairs(records)
    all_summary = summarize(pairs)
    sensitivity_pairs = [r for r in pairs if not r["corrected_pair"]]
    sensitivity_summary = summarize(sensitivity_pairs)
    return {
        "selected_observations": len(selected),
        "matched_pairs": len(pairs),
        "incomplete_pairs": incomplete,
        "corrected_pairs": sum(r["corrected_pair"] for r in pairs),
        "pairs": pairs,
        "all_summary": all_summary,
        "sensitivity_summary": sensitivity_summary,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/machine_cycle_calibration"))
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    data_path = args.data_dir / "machine_cycle_observations.csv"
    if not data_path.exists():
        data_path = args.data_dir / "machine_cycle_observations.csv.gz"
    if not data_path.exists():
        parser.error(f"Could not find normalized observations in {args.data_dir}")
    result = analyze(load_observations(data_path))
    output = args.output_dir or args.data_dir / "point_count_analysis"
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "matched_pairs.csv", result["pairs"])
    write_csv(output / "condition_composition_summary.csv", result["all_summary"])
    write_csv(output / "sensitivity_without_corrected_pair.csv", result["sensitivity_summary"])
    write_report(output / "analysis_report.md", result["selected_observations"], result["pairs"],
                 result["incomplete_pairs"], result["all_summary"], result["sensitivity_summary"])
    metrics = {k: result[k] for k in ("selected_observations", "matched_pairs", "corrected_pairs", "incomplete_pairs")}
    metrics["status"] = "experimental_only_not_connected_to_production"
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Selected observations: {result['selected_observations']}")
    print(f"Matched point/segment-count pairs: {result['matched_pairs']}")
    print(f"Composition/condition summaries: {len(result['all_summary'])}")
    print(f"Pairs containing corrected observation: {result['corrected_pairs']}")
    print(f"Report: {output / 'analysis_report.md'}")
    print("Production estimator unchanged.")


if __name__ == "__main__":
    main()
