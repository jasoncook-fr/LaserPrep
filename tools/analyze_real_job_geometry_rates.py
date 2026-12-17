#!/usr/bin/env python3
"""Describe complete-cycle runtime against operation lengths and geometry density.

Research-only diagnostic for real batch jobs. Ratios are complete machine-cycle
seconds per geometry kilometre, not laser-on speeds. No estimator is selected.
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

from booking_estimator.empirical_runtime_candidate import eligible_rows


def _median(values):
    values = sorted(float(v) for v in values)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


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
    if len(x) < 2:
        return None
    mx, my = sum(x) / len(x), sum(y) / len(y)
    dx, dy = [v - mx for v in x], [v - my for v in y]
    denom = math.sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
    return sum(a * b for a, b in zip(dx, dy)) / denom if denom else None


def _spearman(x, y):
    if len(x) < 3:
        return None
    return _pearson(_rank(x), _rank(y))


def _f(value):
    return round(value, 6) if value is not None else None


def analyse(rows):
    jobs = []
    for row in rows:
        item = dict(row)
        actual = float(row["actual_runtime_seconds"])
        cut_km = float(row["cut_length_mm"]) / 1000.0
        vector_km = float(row["vector_length_mm"]) / 1000.0
        total_km = cut_km + vector_km
        segments = float(row["total_segment_count"])
        item.update({
            "actual_runtime_seconds": actual,
            "cut_km": cut_km,
            "vector_km": vector_km,
            "total_operation_km": total_km,
            "segments_per_total_km": segments / total_km if total_km else None,
            "complete_cycle_seconds_per_cut_km": actual / cut_km if cut_km else None,
            "complete_cycle_seconds_per_total_km": actual / total_km if total_km else None,
        })
        jobs.append(item)

    groups = defaultdict(list)
    for job in jobs:
        groups[(job["machine"], job["jct_condition"])].append(job)

    condition_summaries = []
    for (machine, condition), group in sorted(groups.items()):
        cut_rates = [r["complete_cycle_seconds_per_cut_km"] for r in group
                     if r["complete_cycle_seconds_per_cut_km"] is not None]
        total_rates = [r["complete_cycle_seconds_per_total_km"] for r in group
                       if r["complete_cycle_seconds_per_total_km"] is not None]
        condition_summaries.append({
            "machine": machine,
            "jct_condition": condition,
            "n": len(group),
            "mean_cut_km": _f(sum(r["cut_km"] for r in group) / len(group)),
            "mean_vector_km": _f(sum(r["vector_km"] for r in group) / len(group)),
            "mean_segments": _f(sum(float(r["total_segment_count"]) for r in group) / len(group)),
            "median_complete_cycle_s_per_cut_km": _f(_median(cut_rates)),
            "median_complete_cycle_s_per_total_km": _f(_median(total_rates)),
            "min_complete_cycle_s_per_total_km": _f(min(total_rates) if total_rates else None),
            "max_complete_cycle_s_per_total_km": _f(max(total_rates) if total_rates else None),
            "spearman_segment_density_vs_cycle_s_per_total_km": _f(_spearman(
                [r["segments_per_total_km"] for r in group
                 if r["segments_per_total_km"] is not None],
                [r["complete_cycle_seconds_per_total_km"] for r in group
                 if r["segments_per_total_km"] is not None],
            )),
        })

    actual = [r["actual_runtime_seconds"] for r in jobs]
    correlations = {}
    for key, values in (
        ("cut_length_km", [r["cut_km"] for r in jobs]),
        ("vector_length_km", [r["vector_km"] for r in jobs]),
        ("total_operation_length_km", [r["total_operation_km"] for r in jobs]),
        ("total_segment_count", [float(r["total_segment_count"]) for r in jobs]),
    ):
        correlations[key] = {
            "spearman_vs_actual_runtime": _f(_spearman(values, actual)),
            "pearson_vs_actual_runtime": _f(_pearson(values, actual)),
        }

    # Identify repeated geometry across machine conditions (rounded to 1 micron
    # in the CSV's mm units) without assuming the jobs are otherwise identical.
    geometry_groups = defaultdict(list)
    for job in jobs:
        key = (round(job["cut_km"], 6), round(job["vector_km"], 6),
               int(float(job["total_segment_count"])))
        geometry_groups[key].append(job)
    repeated_geometry = []
    for key, group in geometry_groups.items():
        conditions = {(r["machine"], r["jct_condition"]) for r in group}
        if len(group) > 1 and len(conditions) > 1:
            repeated_geometry.append({
                "cut_km": key[0], "vector_km": key[1], "total_segments": key[2],
                "jobs": [{
                    "file": r.get("file", ""),
                    "machine": r["machine"],
                    "jct_condition": r["jct_condition"],
                    "actual_runtime_seconds": r["actual_runtime_seconds"],
                } for r in group],
            })

    return {
        "raw_eligible_jobs": len(jobs),
        "condition_counts": {
            f"{machine} {condition}": len(group)
            for (machine, condition), group in sorted(groups.items())
        },
        "overall_correlations": correlations,
        "condition_summaries": condition_summaries,
        "repeated_geometry_across_conditions": repeated_geometry,
        "interpretation_limits": [
            "All durations are complete machine-cycle times, not laser-on time.",
            "Seconds per kilometre are descriptive whole-cycle ratios, not physical cutting or vector speeds.",
            "Cut and vector path lengths can both contribute to runtime; seconds per cut kilometre alone therefore cannot isolate cutting time.",
            "Condition groups are small and uneven; the 60W JcT OFF group has only two jobs.",
            "These observational jobs differ in material, thickness, geometry and machine profile; condition contrasts are not isolated causal effects.",
            "The controlled workbook geometry series is fixed at 20,000 mm and does not validate arbitrary distance scaling.",
        ],
        "status": "descriptive_diagnostic_only_no_model_selected",
        "jobs": jobs,
    }


def run(input_csv, output_dir):
    with Path(input_csv).open(newline="", encoding="utf-8-sig") as handle:
        raw = list(csv.DictReader(handle))
    rows = eligible_rows(raw)
    if not rows:
        raise ValueError("No eligible complete vector-only jobs found.")
    result = analyse(rows)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "metrics.json").write_text(
        json.dumps({k: v for k, v in result.items() if k != "jobs"}, indent=2) + "\n",
        encoding="utf-8",
    )
    fields = [
        "file", "machine", "jct_condition", "actual_runtime_seconds",
        "cut_km", "vector_km", "total_operation_km", "total_segment_count",
        "segments_per_total_km", "complete_cycle_seconds_per_cut_km",
        "complete_cycle_seconds_per_total_km",
    ]
    with (output_dir / "job_diagnostics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(result["jobs"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=Path("data/machine_cycle_calibration/real_job_rate_diagnostics"))
    args = parser.parse_args()
    result = run(args.batch_summary_csv, args.output_dir)
    print("REAL-JOB GEOMETRY/RUNTIME DIAGNOSTIC")
    print(f"Eligible complete vector-only jobs: {result['raw_eligible_jobs']}")
    print("\nCondition / n / median complete-cycle s per total km / range")
    for row in result["condition_summaries"]:
        print(f"{row['machine']} {row['jct_condition']} / {row['n']} / "
              f"{row['median_complete_cycle_s_per_total_km']} / "
              f"{row['min_complete_cycle_s_per_total_km']}–"
              f"{row['max_complete_cycle_s_per_total_km']}")
    print("\nSpearman correlation with actual runtime")
    for name, values in result["overall_correlations"].items():
        print(f"{name}: {values['spearman_vs_actual_runtime']}")
    print(f"\nOutputs: {args.output_dir}")
    print("Descriptive only; no model selected and no production estimator changed.")


if __name__ == "__main__":
    main()
