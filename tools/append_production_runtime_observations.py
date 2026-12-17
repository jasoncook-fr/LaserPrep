#!/usr/bin/env python3
"""Safely append validated production runtime observations to the master ledger.

Dry-run by default:
  python tools/append_production_runtime_observations.py intake.csv

Write only when explicitly requested:
  python tools/append_production_runtime_observations.py intake.csv --apply
"""
from __future__ import annotations

import argparse
import csv
import re
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
DATA = ROOT / "data" / "cut_time_calibration"
sys.path.insert(0, str(TOOLS))

from validate_cut_time_datasets import Report, read_csv, validate_production  # noqa: E402

ID_RE = re.compile(r"^JOB-(\d{4,})$")
REQUIRED_INTAKE = {
    "svg_filename", "machine", "actual_time_seconds", "source_svg_sha256",
    "measurement_method", "quality_status", "geometry_source", "runtime_source",
    "machine_source", "material_source",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intake", type=Path)
    parser.add_argument("--master", type=Path, default=DATA / "production_jobs_master.csv")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Append records to the master CSV. Without this flag, perform a dry run only.",
    )
    args = parser.parse_args()

    try:
        master_fields, master_rows = read_csv(args.master)
        intake_fields, intake_rows = read_csv(args.intake)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    missing_master = REQUIRED_INTAKE - set(master_fields)
    if missing_master:
        print("ERROR: master schema is missing: " + ", ".join(sorted(missing_master)))
        return 1

    missing_intake = set(master_fields) - set(intake_fields)
    if missing_intake:
        print("ERROR: intake CSV is missing master columns: " + ", ".join(sorted(missing_intake)))
        return 1

    report = Report()
    validate_production(args.master, report)
    validate_production(args.intake, report, intake=True)
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    if report.errors:
        for error in report.errors:
            print(f"ERROR: {error}")
        return 1

    existing_ids = {
        (row.get("job_id") or "").strip()
        for row in master_rows
        if (row.get("job_id") or "").strip()
    }
    existing_fingerprints = {
        (
            (row.get("svg_filename") or "").strip(),
            (row.get("source_svg_sha256") or "").strip().lower(),
            (row.get("machine") or "").strip(),
            f"{float((row.get('actual_time_seconds') or '0').strip()):.6f}",
        )
        for row in master_rows
    }
    next_id = max(
        (int(match.group(1)) for value in existing_ids if (match := ID_RE.fullmatch(value))),
        default=0,
    ) + 1

    prepared: list[dict[str, str]] = []
    intake_ids: set[str] = set()
    fingerprints: set[tuple[str, str, str, str]] = set()
    for index, source in enumerate(intake_rows, start=2):
        row = {field: (source.get(field) or "").strip() for field in master_fields}
        missing_values = [
            field for field in REQUIRED_INTAKE
            if not row.get(field, "").strip()
        ]
        if missing_values:
            print(
                f"ERROR: intake row {index} is missing required values: "
                + ", ".join(sorted(missing_values))
            )
            return 1

        job_id = row["job_id"]
        if not job_id:
            while f"JOB-{next_id:04d}" in existing_ids or f"JOB-{next_id:04d}" in intake_ids:
                next_id += 1
            job_id = f"JOB-{next_id:04d}"
            next_id += 1
            row["job_id"] = job_id
        if not ID_RE.fullmatch(job_id):
            print(f"ERROR: intake row {index} has invalid job_id {job_id!r}")
            return 1
        if job_id in existing_ids or job_id in intake_ids:
            print(f"ERROR: intake row {index} reuses job_id {job_id}")
            return 1
        intake_ids.add(job_id)

        fingerprint = (
            row["svg_filename"],
            row["source_svg_sha256"].lower(),
            row["machine"],
            f"{float(row['actual_time_seconds']):.6f}",
        )
        if fingerprint in fingerprints:
            print(
                f"ERROR: duplicate intake observation on row {index}: "
                "same filename, SVG hash, machine and runtime"
            )
            return 1
        if fingerprint in existing_fingerprints:
            print(
                f"WARNING: intake row {index} matches an existing observation "
                "on filename, SVG hash, machine and runtime; verify that this "
                "is a separate physical run before appending."
            )
        fingerprints.add(fingerprint)

        prepared.append(row)

    if not prepared:
        print("No observations to append.")
        return 0

    print(f"Validated {len(prepared)} incoming observation(s):")
    for row in prepared:
        print(
            f"  {row['job_id']} | {row['machine']} | "
            f"{row['actual_time_seconds']} s | {row['svg_filename']}"
        )

    if not args.apply:
        print("\nDRY RUN ONLY: master ledger was not modified.")
        print("Re-run with --apply to append these observations.")
        return 0

    args.master.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", newline="", encoding="utf-8", dir=args.master.parent, delete=False
    ) as handle:
        temp_path = Path(handle.name)
        writer = csv.DictWriter(handle, fieldnames=master_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(master_rows)
        writer.writerows(prepared)

    original_mode = stat.S_IMODE(args.master.stat().st_mode) if args.master.exists() else 0o644
    temp_path.chmod(original_mode)
    temp_path.replace(args.master)
    print(f"Appended {len(prepared)} observation(s) to {args.master}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
