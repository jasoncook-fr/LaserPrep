#!/usr/bin/env python3
"""Normalize the provisional LaserPrep machine-cycle calibration workbook.

Usage:
  python tools/import_machine_cycle_workbook.py path/to/workbook.xlsx [--output-dir DIR] [--machine-power {60,100,all}]

The importer reads cached Excel values (data_only=True), treats blank/error cells
as missing observations, and never derives laser-on speed from complete-cycle time.
"""
from __future__ import annotations
import argparse, ast, csv, hashlib, json, operator, re
from pathlib import Path
from openpyxl import load_workbook

OBS_FIELDS = [
    "source_sheet", "source_cell", "test_series", "operation_type",
    "machine_power_w", "jct", "nominal_speed_pct", "point_count", "segment_count",
    "line_fraction", "spline_fraction", "nominal_distance_mm", "fill_area_mm2",
    "scan_direction", "duration_s", "timing_scope", "quality_flag",
]
MISSING_FIELDS = [field for field in OBS_FIELDS if field != "duration_s"]
PROFILE_FIELDS = ["material_code", "color", "machine_power_w", "jct", "profile_speed_value",
                  "profile_speed_unit", "source_sheet", "source_cell"]

# Explicit corrections confirmed by the experimenter. The source workbook stays unchanged.
CORRECTED_DURATION_CELLS = {
    ("same distance", "N4"): {
        "source_value": 907.0,
        "corrected_value": 1625.0,
        "reason": "User confirmed the recorded duration was 1625 s, not 907 s.",
    },
}


def number(value):
    """Read numeric literals and safe arithmetic-only Excel formulas.

    The source workbook contains formulas without cached results. Loading with
    data_only=True therefore loses many measured durations. This evaluator
    accepts only numeric constants and +, -, *, /; cell references and all
    other Excel functions are deliberately rejected.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str) or not value.startswith("="):
        return None
    operations = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
    }
    try:
        node = ast.parse(value[1:], mode="eval").body
    except SyntaxError as exc:
        raise ValueError(f"Unsupported workbook formula: {value}") from exc

    def evaluate(item):
        if isinstance(item, ast.Constant) and isinstance(item.value, (int, float)):
            return float(item.value)
        if isinstance(item, ast.BinOp) and type(item.op) in operations:
            return operations[type(item.op)](evaluate(item.left), evaluate(item.right))
        raise ValueError(f"Unsupported workbook formula: {value}")

    return float(evaluate(node))


def add_observation(rows, *, sheet, cell, series, operation, machine, jct,
                    speed_pct=None, points=None, segments=None, line=None, spline=None,
                    distance=None, area=None, direction=None, duration=None):
    correction = CORRECTED_DURATION_CELLS.get((sheet, cell))
    if correction:
        if duration != correction["source_value"]:
            raise ValueError(
                f"Expected {correction['source_value']} s at {sheet}!{cell} before applying "
                f"user-confirmed correction; found {duration!r}. Review the workbook mapping."
            )
        duration = correction["corrected_value"]
        quality = "user_confirmed_correction"
    else:
        quality = "confounded_distance" if series.startswith("bad_distance") else (
            "jct_unspecified" if operation == "filled_engraving" else "")
    rows.append({
        "source_sheet": sheet, "source_cell": cell, "test_series": series,
        "operation_type": operation, "machine_power_w": machine, "jct": jct,
        "nominal_speed_pct": speed_pct, "point_count": points, "segment_count": segments,
        "line_fraction": line, "spline_fraction": spline,
        "nominal_distance_mm": distance, "fill_area_mm2": area,
        "scan_direction": direction, "duration_s": duration,
        "timing_scope": "complete_machine_cycle", "quality_flag": quality,
    })


def extract(path: Path):
    wb = load_workbook(path, data_only=False, read_only=True)
    rows = []
    ws = wb["same distance"]
    groups = [(1, 100), (14, 50), (27, 20), (35, 10), (43, 5)]
    conditions = [(100, "ON", 3), (100, "OFF", 5), (60, "ON", 7), (60, "OFF", 9)]
    for header_row, speed in groups:
        for row in range(header_row + 3, header_row + 8):
            line = number(ws.cell(row, 1).value)
            spline = number(ws.cell(row, 2).value)
            if line is None or spline is None:
                continue
            for machine, jct, col in conditions:
                add_observation(rows, sheet=ws.title, cell=ws.cell(row, col).coordinate,
                    series=f"same_distance_800pt_{speed}pct", operation="vector_cut_test",
                    machine=machine, jct=jct, speed_pct=speed, points=800, segments=400,
                    line=line, spline=spline, distance=20000,
                    duration=number(ws.cell(row, col).value))
            right_conditions = [(100, "ON", 14), (100, "OFF", 16), (60, "ON", 18), (60, "OFF", 20)]
            for machine, jct, col in right_conditions:
                add_observation(rows, sheet=ws.title, cell=ws.cell(row, col).coordinate,
                    series=f"same_distance_1600pt_{speed}pct", operation="vector_cut_test",
                    machine=machine, jct=jct, speed_pct=speed, points=1600, segments=800,
                    line=line, spline=spline, distance=20000,
                    duration=number(ws.cell(row, col).value))

    # Filled tests identify machine and scan direction, but do not state JcT.
    fill_groups = [(11, 100), (24, 50)]
    fill_conditions = [(100, None, "normal", 3), (100, None, "left_to_right", 5),
                       (60, None, "normal", 7), (60, None, "left_to_right", 9)]
    for first_row, speed in fill_groups:
        for row in range(first_row, first_row + 3):
            label = ws.cell(row, 1).value
            match = re.search(r"([\d.]+)\s*[x×]\s*([\d.]+)\s*mm", str(label or ""), re.I)
            if not match:
                continue
            area = float(match.group(1)) * float(match.group(2))
            for machine, jct, direction, col in fill_conditions:
                add_observation(rows, sheet=ws.title, cell=ws.cell(row, col).coordinate,
                    series=f"filled_engraving_{speed}pct", operation="filled_engraving",
                    machine=machine, jct=jct, speed_pct=speed, points=800, segments=None,
                    area=area, direction=direction, duration=number(ws.cell(row, col).value))

    # Historical series whose reported distance changes with spline fraction.
    bad = wb["bad distance"]
    bad_groups = [(7, 100, "bad_distance_800pt_100pct"), (20, 50, "bad_distance_800pt_50pct")]
    bad_conditions = [(100, "ON", 10), (100, "OFF", 12), (60, "ON", 14), (60, "OFF", 16)]
    for first_row, speed, series in bad_groups:
        for row in range(first_row, first_row + 5):
            line = number(bad.cell(row, 8).value)
            spline = number(bad.cell(row, 9).value)
            distance = number(bad.cell(row, 18).value)
            if line is None or spline is None:
                continue
            for machine, jct, col in bad_conditions:
                add_observation(rows, sheet=bad.title, cell=bad.cell(row, col).coordinate,
                    series=series, operation="vector_cut_test", machine=machine, jct=jct,
                    speed_pct=speed, points=800, segments=400, line=line, spline=spline,
                    distance=distance, duration=number(bad.cell(row, col).value))

    profiles = []
    sp = wb["Speed per color per material"]
    colors = [("Blue", 2), ("Red", 4), ("Green", 6), ("Yellow", 8), ("Magenta", 10), ("Black", 12)]
    for row in range(3, sp.max_row + 1):
        material = sp.cell(row, 1).value
        if not material:
            continue
        for color, first_col in colors:
            for machine, jct, col in [(100, "ON", first_col), (60, "OFF", first_col + 1)]:
                profiles.append({
                    "material_code": str(material).strip(), "color": color,
                    "machine_power_w": machine, "jct": jct,
                    "profile_speed_value": number(sp.cell(row, col).value),
                    "profile_speed_unit": "percent",
                    "source_sheet": sp.title, "source_cell": sp.cell(row, col).coordinate,
                })
    return rows, profiles


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data/machine_cycle_calibration"))
    parser.add_argument("--machine-power", choices=("60", "100", "all"), default="60",
                        help="Machine power to export; defaults to 60W for the active estimator dataset.")
    args = parser.parse_args()
    observations, profiles = extract(args.workbook)
    if args.machine_power != "all":
        selected_power = int(args.machine_power)
        observations = [row for row in observations if row["machine_power_w"] == selected_power]
        profiles = [row for row in profiles if row["machine_power_w"] == selected_power]
    measured = [row for row in observations if row["duration_s"] is not None]
    missing = [row for row in observations if row["duration_s"] is None]
    write_csv(args.output_dir / "machine_cycle_observations.csv", OBS_FIELDS, measured)
    write_csv(args.output_dir / "missing_conditions.csv", MISSING_FIELDS, missing)
    write_csv(args.output_dir / "material_color_speed_profiles.csv", PROFILE_FIELDS, profiles)
    manifest = {
        "dataset_status": "provisional_60w_only" if args.machine_power == "60" else (
            "provisional_100w_only" if args.machine_power == "100" else "provisional_all_machine_powers"
        ),
        "machine_power_filter_w": None if args.machine_power == "all" else int(args.machine_power),
        "source_workbook": args.workbook.name,
        "source_sha256": hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
        "timing_scope": "complete_machine_cycle",
        "timing_includes": ["laser_processing", "head_travel", "machine_movements", "other_overhead"],
        "planned_condition_rows": len(observations),
        "observation_rows": len(measured),
        "measured_observations": len(measured),
        "missing_observations": len(missing),
        "material_color_profile_rows": len(profiles),
        "user_confirmed_duration_corrections": [
            {"source_sheet": sheet, "source_cell": cell, **details}
            for (sheet, cell), details in CORRECTED_DURATION_CELLS.items()
            if args.machine_power != "60"
        ],
        "notes": [
            "Blank or formula-error duration cells are exported to missing_conditions.csv, not converted to zero.",
            "Same-distance series are the primary controlled geometry data.",
            "Bad-distance series are retained with quality_flag=confounded_distance.",
            "Filled engraving JcT is unspecified in the workbook and is left blank.",
            "Material/color speed profile values are percentages, as confirmed by the experimenter.",
            ("The same distance sheet cell N4 is corrected from 907 s to 1625 s by explicit user confirmation; this is a 100W observation and is excluded from the 60W-only export." if args.machine_power == "60" else "The same distance sheet cell N4 is corrected from 907 s to 1625 s by explicit user confirmation; the source workbook is left unchanged."),
            "The default export is restricted to 60W; use --machine-power all only for an explicitly mixed-power archival export.",
            "This dataset is not yet merged into production runtime coefficients.",
        ],
    }
    manifest_path = args.output_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
