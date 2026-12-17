#!/usr/bin/env python3
"""Validate LaserPrep runtime observation ledgers and incoming production-job CSVs.

Run from any directory:
  python tools/validate_cut_time_datasets.py
  python tools/validate_cut_time_datasets.py --intake path/to/intake.csv

This tool validates data structure and provenance consistency. It does not fit
models, infer missing metadata, or modify any CSV.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "cut_time_calibration"

PRODUCTION_REQUIRED = {
    "job_id", "svg_filename", "machine", "actual_time_seconds",
    "source_svg_sha256", "measurement_method", "quality_status",
    "source_svg_path", "runtime_source", "machine_source", "material_source", "optim_vectors", "jct_curves",
    "profile_filename", "profile_candidate_filename", "profile_match_type",
    "material_family", "material_thickness_mm",
}
CONTROLLED_REQUIRED = {
    "record_id", "machine", "measurement_type", "actual_time_seconds",
}
GEOMETRY_REQUIRED = {
    "job_id", "source_svg_sha256", "geometry_fingerprint",
    "geometry_extraction_version", "geometry_source", "svg_path_count", "total_point_count",
    "total_segment_count", "blue_cut_path_count", "blue_cut_straight_mm",
    "blue_cut_curve_mm", "green_vector_path_count", "green_vector_mm",
    "red_vector_path_count", "red_vector_mm", "black_stroke_path_count",
    "black_stroke_length_mm", "black_fill_path_count", "black_fill_area_mm2",
    "unclassified_path_count", "unsupported_path_count", "geometry_quality_status",
}
GEOMETRY_NUMERIC_FIELDS = {
    "svg_path_count", "total_point_count", "total_segment_count",
    "blue_cut_path_count", "blue_cut_straight_mm", "blue_cut_curve_mm",
    "green_vector_path_count", "green_vector_mm", "red_vector_path_count",
    "red_vector_mm", "black_stroke_path_count", "black_stroke_length_mm",
    "black_fill_path_count", "black_fill_area_mm2", "unclassified_path_count",
    "unsupported_path_count", "unit_scale_to_mm",
}
GEOMETRY_COUNT_FIELDS = {
    "svg_path_count", "total_point_count", "total_segment_count",
    "blue_cut_path_count", "green_vector_path_count", "red_vector_path_count",
    "black_stroke_path_count", "black_fill_path_count", "unclassified_path_count",
    "unsupported_path_count",
}
VALID_MACHINES = {"60W", "100W"}
VALID_TOGGLE = {"", "ON", "OFF"}
VALID_PROFILE_MATCH = {"", "exact", "rounded_up", "unresolved", "unknown"}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.checked = 0

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing CSV header")
        return list(reader.fieldnames), list(reader)


def numeric(value: str | None) -> float | None:
    if value is None or value.strip() == "":
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def validate_production(path: Path, report: Report, *, intake: bool = False) -> None:
    label = str(path)
    try:
        fields, rows = read_csv(path)
    except (OSError, ValueError, csv.Error) as exc:
        report.error(f"{label}: cannot read CSV: {exc}")
        return

    missing = PRODUCTION_REQUIRED - set(fields)
    if missing:
        report.error(f"{label}: missing columns: {', '.join(sorted(missing))}")
        return

    ids: set[str] = set()
    hashes: dict[str, list[dict[str, str]]] = defaultdict(list)

    for line, row in enumerate(rows, start=2):
        report.checked += 1
        prefix = f"{label}:{line}"
        job_id = (row.get("job_id") or "").strip()
        if job_id:
            if job_id in ids:
                report.error(f"{prefix}: duplicate job_id {job_id}")
            ids.add(job_id)
        elif not intake:
            report.error(f"{prefix}: job_id is required in the master ledger")

        filename = (row.get("svg_filename") or "").strip()
        if not filename and not intake:
            report.error(f"{prefix}: svg_filename is required")

        machine = (row.get("machine") or "").strip()
        if machine and machine not in VALID_MACHINES:
            report.error(f"{prefix}: unsupported machine {machine!r}")
        elif not machine and not intake:
            report.error(f"{prefix}: machine is required in the master ledger")

        runtime_raw = (row.get("actual_time_seconds") or "").strip()
        runtime = numeric(runtime_raw)
        if runtime_raw and (runtime is None or not math.isfinite(runtime) or runtime <= 0):
            report.error(f"{prefix}: actual_time_seconds must be a positive number")
        elif not runtime_raw and not intake:
            report.error(f"{prefix}: actual_time_seconds is required in the master ledger")

        for key in ("optim_vectors", "jct_curves"):
            value = (row.get(key) or "").strip().upper()
            if value not in VALID_TOGGLE:
                report.error(f"{prefix}: {key} must be ON, OFF or blank")

        sha = (row.get("source_svg_sha256") or "").strip().lower()
        if sha:
            if not SHA256_RE.fullmatch(sha):
                report.error(f"{prefix}: source_svg_sha256 must contain 64 hex characters")
            else:
                hashes[sha].append(row)

        thickness = numeric(row.get("material_thickness_mm"))
        if (row.get("material_thickness_mm") or "").strip() and thickness is None:
            report.error(f"{prefix}: material_thickness_mm must be numeric")
        candidate_thickness = numeric(row.get("profile_candidate_thickness_mm"))
        if (row.get("profile_candidate_thickness_mm") or "").strip() and candidate_thickness is None:
            report.error(f"{prefix}: profile_candidate_thickness_mm must be numeric")

        match_type = (row.get("profile_match_type") or "").strip().lower()
        if match_type not in VALID_PROFILE_MATCH:
            report.error(f"{prefix}: invalid profile_match_type {match_type!r}")
        if match_type in {"exact", "rounded_up"}:
            if not (row.get("profile_candidate_filename") or "").strip():
                report.error(f"{prefix}: a profile candidate filename is required for {match_type}")
            if thickness is None or candidate_thickness is None:
                report.error(f"{prefix}: requested and candidate profile thicknesses are required for {match_type}")
            else:
                if match_type == "exact" and abs(thickness - candidate_thickness) > 1e-9:
                    report.error(f"{prefix}: exact profile thickness does not equal requested thickness")
                if match_type == "rounded_up" and candidate_thickness <= thickness:
                    report.error(f"{prefix}: rounded_up profile must be thicker than requested material")

        source_path = (row.get("source_svg_path") or "").strip()
        if source_path:
            candidate = (ROOT / source_path).resolve()
            if ROOT.resolve() not in candidate.parents:
                report.error(f"{prefix}: source_svg_path must remain inside the repository")
            elif not candidate.is_file():
                report.error(f"{prefix}: source SVG does not exist: {source_path}")
            elif sha and SHA256_RE.fullmatch(sha):
                digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
                if digest != sha:
                    report.error(f"{prefix}: source SVG checksum mismatch for {source_path}")
        elif not intake and sha:
            report.warning(f"{prefix}: checksum is recorded but source_svg_path is blank; source file is not archived in this repository")

        if not intake:
            # Older master rows predate the provenance columns. Preserve them,
            # but make the missing provenance visible for later enrichment.
            if not (row.get("measurement_method") or "").strip():
                report.warning(f"{prefix}: legacy row has no measurement_method")
            if not (row.get("quality_status") or "").strip():
                report.warning(f"{prefix}: legacy row has no quality_status")

    for sha, repeated in hashes.items():
        if len(repeated) > 1:
            missing_group = [
                row.get("job_id", "") for row in repeated
                if not (row.get("observation_group_id") or "").strip()
            ]
            if missing_group:
                report.warning(
                    f"{label}: SHA-256 {sha[:12]} appears in multiple runs; "
                    f"assign observation_group_id after confirming geometry equivalence "
                    f"(rows: {', '.join(missing_group)})"
                )

    if intake:
        for line, row in enumerate(rows, start=2):
            for key in ("svg_filename", "machine", "actual_time_seconds"):
                if not (row.get(key) or "").strip():
                    report.warning(f"{label}:{line}: intake field {key} is still blank")


def validate_controlled(path: Path, report: Report) -> None:
    try:
        fields, rows = read_csv(path)
    except (OSError, ValueError, csv.Error) as exc:
        report.error(f"{path}: cannot read CSV: {exc}")
        return
    missing = CONTROLLED_REQUIRED - set(fields)
    if missing:
        report.error(f"{path}: missing columns: {', '.join(sorted(missing))}")
        return

    ids: set[str] = set()
    for line, row in enumerate(rows, start=2):
        report.checked += 1
        prefix = f"{path}:{line}"
        record_id = (row.get("record_id") or "").strip()
        if not record_id:
            report.error(f"{prefix}: record_id is required")
        elif record_id in ids:
            report.error(f"{prefix}: duplicate record_id {record_id}")
        ids.add(record_id)

        machine = (row.get("machine") or "").strip()
        if machine and machine not in VALID_MACHINES:
            report.error(f"{prefix}: unsupported machine {machine!r}")

        runtime_raw = (row.get("actual_time_seconds") or "").strip()
        runtime = numeric(runtime_raw)
        if runtime is None or not math.isfinite(runtime) or runtime <= 0:
            report.error(f"{prefix}: actual_time_seconds must be a positive number")



def validate_geometry(path: Path, master_path: Path, report: Report) -> None:
    try:
        fields, rows = read_csv(path)
        _, master_rows = read_csv(master_path)
    except (OSError, ValueError, csv.Error) as exc:
        report.error(f"{path}: cannot read geometry/master CSV: {exc}")
        return

    missing = GEOMETRY_REQUIRED - set(fields)
    if missing:
        report.error(f"{path}: missing columns: {', '.join(sorted(missing))}")
        return

    jobs = {
        (row.get("job_id") or "").strip(): row
        for row in master_rows
        if (row.get("job_id") or "").strip()
    }
    seen: set[tuple[str, str]] = set()
    for line, row in enumerate(rows, start=2):
        report.checked += 1
        prefix = f"{path}:{line}"
        job_id = (row.get("job_id") or "").strip()
        version = (row.get("geometry_extraction_version") or "").strip()
        if not job_id or job_id not in jobs:
            report.error(f"{prefix}: job_id {job_id!r} is not present in the production ledger")
            continue
        if not version:
            report.error(f"{prefix}: geometry_extraction_version is required")
        key = (job_id, version)
        if key in seen:
            report.error(f"{prefix}: duplicate geometry extraction for {job_id} / {version}")
        seen.add(key)

        source_hash = (row.get("source_svg_sha256") or "").strip().lower()
        if not SHA256_RE.fullmatch(source_hash):
            report.error(f"{prefix}: source_svg_sha256 must contain 64 hex characters")
        geometry_fingerprint = (row.get("geometry_fingerprint") or "").strip().lower()
        if not SHA256_RE.fullmatch(geometry_fingerprint):
            report.error(f"{prefix}: geometry_fingerprint must contain 64 hex characters")
        master_hash = (jobs[job_id].get("source_svg_sha256") or "").strip().lower()
        if master_hash and source_hash and source_hash != master_hash:
            report.error(f"{prefix}: geometry checksum does not match production observation {job_id}")

        for key_name in ("geometry_source", "geometry_quality_status"):
            if not (row.get(key_name) or "").strip():
                report.error(f"{prefix}: {key_name} is required")

        for field in GEOMETRY_NUMERIC_FIELDS:
            raw = (row.get(field) or "").strip()
            if not raw:
                continue
            value = numeric(raw)
            if value is None or not math.isfinite(value) or value < 0:
                report.error(f"{prefix}: {field} must be a finite non-negative number")
            elif field in GEOMETRY_COUNT_FIELDS and not value.is_integer():
                report.error(f"{prefix}: {field} must be an integer count")

        transform = (row.get("transform_detected") or "").strip().lower()
        if transform not in {"", "true", "false", "unknown"}:
            report.error(f"{prefix}: transform_detected must be true, false, unknown or blank")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master", type=Path, default=DATA / "production_jobs_master.csv")
    parser.add_argument("--controlled", type=Path, default=DATA / "controlled_tests_master.csv")
    parser.add_argument("--intake", type=Path, help="Optional incoming production observation CSV")
    parser.add_argument("--geometry", type=Path, default=DATA / "production_job_geometry_features.csv")
    parser.add_argument("--skip-controlled", action="store_true")
    parser.add_argument("--skip-geometry", action="store_true")
    args = parser.parse_args()

    report = Report()
    validate_production(args.master, report)
    if not args.skip_controlled:
        validate_controlled(args.controlled, report)
    if not args.skip_geometry:
        validate_geometry(args.geometry, args.master, report)
    if args.intake:
        validate_production(args.intake, report, intake=True)

    print(f"Checked {report.checked} data rows.")
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    print(f"Result: {len(report.errors)} error(s), {len(report.warnings)} warning(s).")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
