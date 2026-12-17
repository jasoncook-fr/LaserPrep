#!/usr/bin/env python3
"""Audit runtime calibration data before fitting experimental estimator v2.

This is an audit-only tool. It does not fit a model, modify source CSVs, or
change production estimation. It checks condition provenance, eligibility,
repeated-geometry groups, and suspicious geometry measurements.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


OPT_FIELDS = (
    "optim_vectors", "vector_optimization_condition",
    "vector_optimization", "optimization_vectors",
)
JCT_FIELDS = ("jct_curves", "jct_condition")
GROUP_FIELDS = ("observation_group_id", "geometry_group_id", "experiment_group")
HASH_FIELDS = ("source_svg_sha256", "svg_sha256", "source_hash")
FILE_FIELDS = ("file", "svg_filename", "filename", "source_file")
# These two documents were directly compared: their 96 ordered SVG path
# geometries and path attributes match. The document metadata differs.
KNOWN_SAME_GEOMETRY = {
    "4m58s_60W_CB-1mm_OPT_ON.svg": "SAME-GEOMETRY-OPT-001",
    "17m52s_60W_CB-1mm_OPT-OFF.svg": "SAME-GEOMETRY-OPT-001",
}


def first_value(row, fields):
    values = [(field, str(row.get(field, "")).strip())
              for field in fields if str(row.get(field, "")).strip()]
    return values


def normalize_toggle(value, kind):
    text = str(value).strip().lower()
    if not text:
        return None
    if kind == "optim":
        if text in {"on", "1", "true", "yes", "optim. vectors on",
                    "optimization on", "optimisation on"}:
            return "ON"
        if text in {"off", "0", "false", "no", "optim. vectors off",
                    "optimization off", "optimisation off"}:
            return "OFF"
    else:
        if text in {"on", "1", "true", "yes", "jct on",
                    "jct courbes on", "joint curves on"}:
            return "ON"
        if text in {"off", "0", "false", "no", "jct off",
                    "jct courbes off", "joint curves off"}:
            return "OFF"
    if kind == "optim":
        if re.search(r"\b(on|enabled)\b", text) and "off" not in text:
            return "ON"
        if re.search(r"\b(off|disabled)\b", text):
            return "OFF"
    else:
        if re.search(r"\b(on|enabled)\b", text) and "off" not in text:
            return "ON"
        if re.search(r"\b(off|disabled)\b", text):
            return "OFF"
    return "UNRECOGNIZED:" + str(value).strip()


def resolve_toggle(row, fields, kind):
    raw = first_value(row, fields)
    normalized = [(field, normalize_toggle(value, kind))
                  for field, value in raw]
    recognized = {value for _, value in normalized if value in {"ON", "OFF"}}
    conflict = len(recognized) > 1
    chosen = next((value for _, value in normalized
                   if value in {"ON", "OFF"}), None)
    unrecognized = [f"{field}={value}" for field, value in normalized
                    if value and value not in {"ON", "OFF"}]
    return chosen, conflict, normalized, unrecognized


def number(row, key):
    try:
        value = float(row.get(key, ""))
        return value if value == value and abs(value) != float("inf") else None
    except (TypeError, ValueError):
        return None


def geometry_group(row, filename, index):
    explicit = first_value(row, GROUP_FIELDS)
    if explicit:
        return "group:" + explicit[0][1], "explicit_group:" + explicit[0][0]
    hashes = first_value(row, HASH_FIELDS)
    if hashes:
        return "sha256:" + hashes[0][1].lower(), "source_hash:" + hashes[0][0]
    base = Path(filename).name
    if base in KNOWN_SAME_GEOMETRY:
        return "group:" + KNOWN_SAME_GEOMETRY[base], "verified_manual_geometry_pair"
    if base:
        return "filename:" + base, "same_filename_provisional_group"
    return "unassigned_row:" + str(index), "no_geometry_group_key"


def audit_rows(rows):
    audited = []
    condition_counts = Counter()
    groups = defaultdict(list)
    problems = Counter()

    for index, row in enumerate(rows, start=2):
        names = first_value(row, FILE_FIELDS)
        filename = names[0][1] if names else ""
        optim, optim_conflict, optim_sources, optim_unknown = resolve_toggle(
            row, OPT_FIELDS, "optim")
        jct, jct_conflict, jct_sources, jct_unknown = resolve_toggle(
            row, JCT_FIELDS, "jct")
        group, group_source = geometry_group(row, filename, index)
        actual = number(row, "actual_runtime_seconds")
        if actual is None:
            actual = number(row, "actual_time_seconds")
        cut = number(row, "cut_length_mm")
        vector = number(row, "vector_length_mm")
        segments = number(row, "total_segment_count")
        fill = number(row, "fill_area_mm2")
        unmeasured_fill = number(row, "fill_area_unmeasured_element_count")
        unmapped = number(row, "unmapped_length_mm")

        reasons = []
        if actual is None or actual <= 0:
            reasons.append("missing_or_invalid_runtime")
        if cut is None:
            reasons.append("missing_cut_length")
        if vector is None:
            reasons.append("missing_vector_length")
        if segments is None:
            reasons.append("missing_segment_count")
        if fill is None or fill != 0:
            reasons.append("fill_area_not_confirmed_zero")
        if unmeasured_fill is None or unmeasured_fill != 0:
            reasons.append("unmeasured_fill_not_confirmed_zero")
        if row.get("analysis_status") != "ok":
            reasons.append("analysis_status_not_ok")
        if row.get("coverage_status") != "complete":
            reasons.append("coverage_not_complete")
        if row.get("machine") not in {"60W", "100W"}:
            reasons.append("unknown_machine")
        if jct is None:
            reasons.append("jct_condition_missing_or_unrecognized")
        if unmapped is None or unmapped > 50:
            reasons.append("unmapped_length_missing_or_over_50mm")

        if optim is None:
            v2_reasons = ["optim_vectors_missing_or_unrecognized"]
        else:
            v2_reasons = []
        if optim_conflict:
            v2_reasons.append("conflicting_optim_vectors_fields")
        if jct_conflict:
            v2_reasons.append("conflicting_jct_fields")
        v2_reasons.extend(optim_unknown + jct_unknown)

        baseline_eligible = not reasons
        v2_condition_eligible = baseline_eligible and optim is not None and not (
            optim_conflict or jct_conflict or optim_unknown or jct_unknown
        )
        if cut is not None and vector == 0 and cut >= 1000:
            problems["zero_vector_with_substantial_cut_length"] += 1
            v2_reasons.append("zero_vector_length_with_cut_length_at_least_1000mm")

        condition = (row.get("machine", ""), "JcT " + str(jct) if jct else "JcT UNKNOWN",
                     "Optim. Vectors " + str(optim) if optim else "Optim. Vectors UNKNOWN")
        condition_counts[condition] += 1
        groups[group].append({
            "file": filename, "csv_row": index, "actual_runtime_seconds": actual,
            "machine": row.get("machine", ""), "jct": jct or "",
            "jct_source": row.get("jct_source", ""),
            "optim_vectors": optim or "",
            "optim_vectors_source": row.get("vector_optimization_source", ""),
            "material_code": row.get("material_code", ""),
            "material_thickness_mm": row.get("material_thickness_mm", ""),
            "lcf_profile_file": row.get("lcf_profile_file", ""),
        })

        audited.append({
            "csv_row": index, "file": filename, "machine": row.get("machine", ""),
            "actual_runtime_seconds": actual, "jct_condition_resolved": jct or "",
            "jct_source": row.get("jct_source", ""),
            "optim_vectors_resolved": optim or "",
            "vector_optimization_source": row.get("vector_optimization_source", ""),
            "material_code": row.get("material_code", ""),
            "material_thickness_mm": row.get("material_thickness_mm", ""),
            "lcf_profile_file": row.get("lcf_profile_file", ""),
            "geometry_group": group,
            "geometry_group_source": group_source,
            "baseline_eligible": baseline_eligible,
            "baseline_exclusion_reasons": ";".join(reasons),
            "v2_condition_eligible": v2_condition_eligible,
            "v2_exclusion_reasons": ";".join(v2_reasons),
            "cut_length_mm": cut, "vector_length_mm": vector,
            "total_segment_count": segments,
            "optim_source_values": json.dumps(optim_sources),
            "jct_source_values": json.dumps(jct_sources),
        })
        if optim_conflict:
            problems["conflicting_optim_vectors_fields"] += 1
        if jct_conflict:
            problems["conflicting_jct_fields"] += 1
        if optim_unknown or jct_unknown:
            problems["unrecognized_condition_values"] += 1

    repeated_groups = {
        group: files for group, files in groups.items()
        if len(files) > 1 and not group.startswith("unassigned_row:")
    }
    independent_groups = len(groups)
    return {
        "row_count": len(rows),
        "baseline_eligible_count": sum(r["baseline_eligible"] for r in audited),
        "v2_condition_eligible_count": sum(r["v2_condition_eligible"] for r in audited),
        "geometry_group_count_including_unassigned_rows": independent_groups,
        "repeated_geometry_group_count": len(repeated_groups),
        "condition_counts": [
            {"machine": key[0], "jct": key[1], "optim_vectors": key[2], "n": value}
            for key, value in sorted(condition_counts.items())
        ],
        "repeated_geometry_groups": repeated_groups,
        "problem_counts": dict(problems),
        "rows": audited,
        "limitations": [
            "A file SHA-256 identifies a document, not necessarily its vector geometry.",
            "lcf_joint_curves_raw is deliberately not treated as a JcT toggle; it is a raw geometry/feature field, not an explicit condition label.",
            "Only the explicitly documented SAME-GEOMETRY-OPT-001 filename pair is grouped by verified path geometry when hashes differ.",
            "Rows sharing an exact filename are provisionally grouped when no stronger key exists; verify that filenames were not reused for different source geometry.",
            "Other geometry variants require a supplied observation_group_id/geometry_group_id or canonical geometry fingerprint.",
            "This audit does not fit, select, or validate an estimator.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    with args.batch_summary_csv.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit("Input CSV contains no data rows.")

    result = audit_rows(rows)
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "runtime_v2_data_audit.json").write_text(
        json.dumps({k: v for k, v in result.items() if k != "rows"},
                   indent=2) + "\n", encoding="utf-8")
    with (out / "runtime_v2_row_audit.csv").open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result["rows"][0]))
        writer.writeheader()
        writer.writerows(result["rows"])

    print("RUNTIME ESTIMATOR V2 — DATA AUDIT ONLY")
    print(f"Rows: {result['row_count']}")
    print(f"Baseline-eligible rows: {result['baseline_eligible_count']}")
    print(f"V2 condition-complete rows: {result['v2_condition_eligible_count']}")
    print(f"Geometry groups (unassigned rows count separately): {result['geometry_group_count_including_unassigned_rows']}")
    print(f"Repeated geometry groups: {result['repeated_geometry_group_count']}")
    print("\nMachine / JcT / Optim. Vectors / n")
    for item in result["condition_counts"]:
        print(f"{item['machine']} / {item['jct']} / {item['optim_vectors']} / {item['n']}")
    print("\nProblem counts")
    for key, value in sorted(result["problem_counts"].items()):
        print(f"{key}: {value}")
    print(f"\nOutputs: {out}")
    print("No model fitted; no source data or production estimator modified.")


if __name__ == "__main__":
    main()
