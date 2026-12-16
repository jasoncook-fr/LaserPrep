#!/usr/bin/env python3
"""Generate controlled SVG geometries for the distance-scaling experiment.

The generator creates one continuous blue vector-cut path per SVG. Geometry
complexity follows the workbook's established calibration labels: 800 points /
400 segments. The point count is a calibration-series label, not a count of
SVG coordinate pairs (cubic Béziers contain control points).

This tool is experimental and does not modify production estimator code.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import random
from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data/machine_cycle_calibration/distance_scaling/geometries"

PAGE_WIDTH_MM = 1000.0
PAGE_HEIGHT_MM = 600.0
PAGE_MARGIN_MM = 25.0
STROKE_WIDTH_MM = 0.01
STROKE_COLOR = "#0000FF"

DEFAULT_MACHINE_POWER_W = 100
DEFAULT_OPT_CONDITION = "ON"
NOMINAL_SPEED_PCT = 100
POINT_COUNT_LABEL = 800
SEGMENT_COUNT = 400
TARGET_LENGTHS_MM = (5000.0, 10000.0, 20000.0)
COMPOSITIONS = ("line", "mixed", "spline")
DEFAULT_REPEATS = 3
DEFAULT_MATERIAL = "CB_2mm"
DEFAULT_THICKNESS_MM = 2.0
# Values read from the loaded proprietary driver profiles shown by the user.
# These are material-profile settings, not universal machine constants.
DRIVER_PROFILE_BY_MACHINE = {
    100: {"driver_power_pct": 50.0, "driver_speed_value": 90.0, "ppi": 500},
    60: {"driver_power_pct": 100.0, "driver_speed_value": 12.6, "ppi": 500},
}

# 40 serpentine rows: 9 horizontal segments per row, 39 connectors.
# One connector is split into two halves, yielding exactly 400 segments.
ROW_COUNT = 40
HORIZONTAL_SEGMENTS_PER_ROW = 9
HORIZONTAL_STEP_MM = 50.0
VERTICAL_STEP_MM = 10.0
SPLIT_CONNECTOR_INDEX = 19
CURVE_CONTROL_OFFSET_RATIO = 0.115
SIMPSON_INTERVALS = 64
SVG_NS = "http://www.w3.org/2000/svg"
INKSCAPE_NS = "http://www.inkscape.org/namespaces/inkscape"
ET.register_namespace("", SVG_NS)
ET.register_namespace("inkscape", INKSCAPE_NS)


@dataclass(frozen=True)
class Segment:
    kind: str
    start: tuple[float, float]
    end: tuple[float, float]
    control1: tuple[float, float] | None = None
    control2: tuple[float, float] | None = None


def _distance(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _bezier_length(segment: Segment) -> float:
    p0, p1, p2, p3 = segment.start, segment.control1, segment.control2, segment.end
    n = SIMPSON_INTERVALS
    total = 0.0
    for i in range(n + 1):
        t = i / n
        omt = 1.0 - t
        dx = (
            3 * omt * omt * (p1[0] - p0[0])
            + 6 * omt * t * (p2[0] - p1[0])
            + 3 * t * t * (p3[0] - p2[0])
        )
        dy = (
            3 * omt * omt * (p1[1] - p0[1])
            + 6 * omt * t * (p2[1] - p1[1])
            + 3 * t * t * (p3[1] - p2[1])
        )
        speed = math.hypot(dx, dy)
        weight = 1 if i in (0, n) else (4 if i % 2 else 2)
        total += weight * speed
    return total / (3 * n)


def _curve_segment(start, end, index) -> Segment:
    dx, dy = end[0] - start[0], end[1] - start[1]
    chord = math.hypot(dx, dy)
    if chord == 0:
        raise ValueError("A generated segment cannot have zero length.")
    nx, ny = -dy / chord, dx / chord
    sign = -1.0 if index % 2 else 1.0
    offset = CURVE_CONTROL_OFFSET_RATIO * chord * sign
    c1 = (
        start[0] + dx / 3.0 + nx * offset,
        start[1] + dy / 3.0 + ny * offset,
    )
    c2 = (
        start[0] + 2.0 * dx / 3.0 + nx * offset,
        start[1] + 2.0 * dy / 3.0 + ny * offset,
    )
    return Segment("C", start, end, c1, c2)


def _base_polyline():
    points = [(0.0, 0.0)]
    horizontal_count = 0
    vertical_count = 0
    for row in range(ROW_COUNT):
        direction = 1.0 if row % 2 == 0 else -1.0
        x, y = points[-1]
        for _ in range(HORIZONTAL_SEGMENTS_PER_ROW):
            x += direction * HORIZONTAL_STEP_MM
            points.append((x, y))
            horizontal_count += 1
        if row < ROW_COUNT - 1:
            if row == SPLIT_CONNECTOR_INDEX:
                y += VERTICAL_STEP_MM / 2.0
                points.append((x, y))
                vertical_count += 1
                y += VERTICAL_STEP_MM / 2.0
                points.append((x, y))
                vertical_count += 1
            else:
                y += VERTICAL_STEP_MM
                points.append((x, y))
                vertical_count += 1
    if horizontal_count != 360 or vertical_count != 40:
        raise AssertionError(
            f"Unexpected base geometry: {horizontal_count} horizontal, "
            f"{vertical_count} vertical segments."
        )
    if len(points) - 1 != SEGMENT_COUNT:
        raise AssertionError("Base geometry does not contain exactly 400 segments.")
    return points


def _mixed_curve_indices():
    """Choose 180 of 360 horizontal and 20 of 40 vertical segments.

    This gives equal line and curve chord-length totals: 9,195 mm each.
    The slight Bézier arc-length increase is measured and reported rather
    than hidden; expected spline fraction is approximately 50.5%.
    """
    horizontal_indices = set()
    vertical_indices = set()
    segment_index = 0
    horizontal_seen = 0
    vertical_seen = 0

    points = _base_polyline()
    for a, b in zip(points, points[1:]):
        if abs(a[1] - b[1]) < 1e-9:
            # Evenly distribute exactly half of the horizontal segments.
            if horizontal_seen % 2 == 0:
                horizontal_indices.add(segment_index)
            horizontal_seen += 1
        else:
            # Evenly distribute exactly half of the vertical segments.
            if vertical_seen % 2 == 0:
                vertical_indices.add(segment_index)
            vertical_seen += 1
        segment_index += 1

    selected = horizontal_indices | vertical_indices
    if len(selected) != 200 or horizontal_seen != 360 or vertical_seen != 40:
        raise AssertionError("Mixed composition assignment is not 200/200 by segment count.")
    return selected


def build_segments(composition: str, target_length_mm: float):
    if composition not in COMPOSITIONS:
        raise ValueError(f"Unknown composition: {composition}")
    if target_length_mm <= 0:
        raise ValueError("Target length must be positive.")

    points = _base_polyline()
    mixed_curves = _mixed_curve_indices() if composition == "mixed" else set()
    raw = []
    for index, (start, end) in enumerate(zip(points, points[1:])):
        is_curve = (
            composition == "spline"
            or (composition == "mixed" and index in mixed_curves)
        )
        raw.append(
            _curve_segment(start, end, index)
            if is_curve else Segment("L", start, end)
        )

    base_length = sum(
        _bezier_length(seg) if seg.kind == "C" else _distance(seg.start, seg.end)
        for seg in raw
    )
    scale = target_length_mm / base_length

    # Center the scaled geometry on the bed while retaining a generous margin.
    all_points = []
    for seg in raw:
        all_points.extend([seg.start, seg.end])
        if seg.kind == "C":
            all_points.extend([seg.control1, seg.control2])
    min_x = min(p[0] for p in all_points)
    max_x = max(p[0] for p in all_points)
    min_y = min(p[1] for p in all_points)
    max_y = max(p[1] for p in all_points)
    width = (max_x - min_x) * scale
    height = (max_y - min_y) * scale
    if width > PAGE_WIDTH_MM - 2 * PAGE_MARGIN_MM or height > PAGE_HEIGHT_MM - 2 * PAGE_MARGIN_MM:
        raise ValueError(
            f"Generated geometry does not fit the bed: {width:.2f} × {height:.2f} mm."
        )
    offset_x = (PAGE_WIDTH_MM - width) / 2.0 - min_x * scale
    offset_y = (PAGE_HEIGHT_MM - height) / 2.0 - min_y * scale

    def transform(point):
        return (point[0] * scale + offset_x, point[1] * scale + offset_y)

    result = []
    for seg in raw:
        result.append(Segment(
            seg.kind,
            transform(seg.start),
            transform(seg.end),
            transform(seg.control1) if seg.control1 else None,
            transform(seg.control2) if seg.control2 else None,
        ))
    return result


def measure_segments(segments):
    line_length = sum(
        _distance(seg.start, seg.end) for seg in segments if seg.kind == "L"
    )
    spline_length = sum(
        _bezier_length(seg) for seg in segments if seg.kind == "C"
    )
    return {
        "line_length_mm": line_length,
        "spline_length_mm": spline_length,
        "measured_path_length_mm": line_length + spline_length,
        "line_fraction": line_length / (line_length + spline_length),
        "spline_fraction": spline_length / (line_length + spline_length),
        "line_segments": sum(seg.kind == "L" for seg in segments),
        "spline_segments": sum(seg.kind == "C" for seg in segments),
    }


def _fmt_point(point):
    # LaserPrep's SVG geometry importer treats SVG user units as PDF points
    # and converts them to mm. Keep physical SVG dimensions in mm while
    # expressing viewBox coordinates and stroke width in points.
    factor = 72.0 / 25.4
    return f"{point[0] * factor:.6f},{point[1] * factor:.6f}"


def write_svg(segments, path: Path, title: str):
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "width": f"{PAGE_WIDTH_MM:g}mm",
            "height": f"{PAGE_HEIGHT_MM:g}mm",
            "viewBox": f"0 0 {PAGE_WIDTH_MM * 72.0 / 25.4:.6f} {PAGE_HEIGHT_MM * 72.0 / 25.4:.6f}",
            "version": "1.1",
        },
    )
    layer = ET.SubElement(
        root,
        f"{{{SVG_NS}}}g",
        {
            f"{{{INKSCAPE_NS}}}groupmode": "layer",
            f"{{{INKSCAPE_NS}}}label": "BLUE - CUT TEST",
        },
    )
    commands = [f"M {_fmt_point(segments[0].start)}"]
    for seg in segments:
        if seg.kind == "L":
            commands.append(f"L {_fmt_point(seg.end)}")
        else:
            commands.append(
                f"C {_fmt_point(seg.control1)} {_fmt_point(seg.control2)} {_fmt_point(seg.end)}"
            )
    ET.SubElement(
        layer,
        f"{{{SVG_NS}}}path",
        {
            "id": "distance-scaling-test-path",
            "d": " ".join(commands),
            "fill": "none",
            "stroke": STROKE_COLOR,
            "stroke-width": f"{STROKE_WIDTH_MM * 72.0 / 25.4:.8f}",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    ET.ElementTree(root).write(
        path, encoding="utf-8", xml_declaration=True
    )


def generate(
    output_dir: Path,
    repeats: int = DEFAULT_REPEATS,
    machine_power_w: int = DEFAULT_MACHINE_POWER_W,
    opt_condition: str = DEFAULT_OPT_CONDITION,
    material: str = DEFAULT_MATERIAL,
    thickness_mm: float = DEFAULT_THICKNESS_MM,
    driver_power_pct: float | None = None,
    driver_speed_value: float | None = None,
    ppi: int | None = None,
):
    if machine_power_w not in {60, 100}:
        raise ValueError("Machine power must be 60W or 100W.")
    opt_condition = opt_condition.upper()
    if opt_condition not in {"ON", "OFF"}:
        raise ValueError("OPT condition must be ON or OFF.")
    if repeats < 1:
        raise ValueError("Repeats must be at least one.")
    profile = DRIVER_PROFILE_BY_MACHINE[machine_power_w]
    driver_power_pct = profile["driver_power_pct"] if driver_power_pct is None else driver_power_pct
    driver_speed_value = profile["driver_speed_value"] if driver_speed_value is None else driver_speed_value
    ppi = profile["ppi"] if ppi is None else ppi
    if not material.strip() or thickness_mm <= 0 or driver_power_pct <= 0 or driver_speed_value <= 0 or ppi <= 0:
        raise ValueError("Material, thickness, driver power, driver speed and PPI must be positive/non-empty.")
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows = []
    run_items = []

    for composition in COMPOSITIONS:
        for target in TARGET_LENGTHS_MM:
            segments = build_segments(composition, target)
            metrics = measure_segments(segments)
            if len(segments) != SEGMENT_COUNT:
                raise AssertionError("Generated segment count changed.")
            if abs(metrics["measured_path_length_mm"] - target) > 0.01:
                raise AssertionError("Generated path length differs from target.")
            if composition == "line" and metrics["spline_segments"] != 0:
                raise AssertionError("Pure-line geometry contains curves.")
            if composition == "spline" and metrics["line_segments"] != 0:
                raise AssertionError("Pure-spline geometry contains lines.")
            if composition == "mixed" and not (
                0.48 <= metrics["line_fraction"] <= 0.52
            ):
                raise AssertionError("Mixed geometry is outside the 50/50 length tolerance.")

            stem = (
                f"{int(target)}mm_{composition}_"
                f"{machine_power_w}W_OPT_{opt_condition}_SPEED-{NOMINAL_SPEED_PCT}"
            )
            filename = f"{stem}.svg"
            svg_path = output_dir / filename
            write_svg(segments, svg_path, stem)
            digest = hashlib.sha256(svg_path.read_bytes()).hexdigest()
            geometry_id = f"dist_{machine_power_w}w_opt_{opt_condition.lower()}_{NOMINAL_SPEED_PCT}pct_{composition}_{int(target)}mm_v1"

            for repeat in range(1, repeats + 1):
                observation_id = f"{geometry_id}_r{repeat}"
                manifest_rows.append({
                    "observation_id": observation_id,
                    "test_date": "",
                    "machine_power_w": machine_power_w,
                    "opt_condition": opt_condition,
                    "nominal_speed_pct": NOMINAL_SPEED_PCT,
                    "material": material,
                    "thickness_mm": f"{thickness_mm:g}",
                    "driver_power_pct": f"{driver_power_pct:g}",
                    "driver_speed_value": f"{driver_speed_value:g}",
                    "ppi": ppi,
                    "timing_scope": "complete_machine_cycle",
                    "duration_s": "",
                    "target_path_length_mm": f"{target:.3f}",
                    "measured_path_length_mm": f"{metrics['measured_path_length_mm']:.6f}",
                    "line_fraction": f"{metrics['line_fraction']:.8f}",
                    "spline_fraction": f"{metrics['spline_fraction']:.8f}",
                    "point_count": POINT_COUNT_LABEL,
                    "segment_count": SEGMENT_COUNT,
                    "geometry_id": geometry_id,
                    "geometry_sha256": digest,
                    "repeat_index": repeat,
                    "source_file": filename,
                    "quality_flag": "",
                    "notes": "Enter complete machine-cycle duration in seconds; use the same SVG for all repeats.",
                })
                run_items.append({
                    "observation_id": observation_id,
                    "geometry_id": geometry_id,
                    "repeat_index": repeat,
                    "source_file": filename,
                })

    # Reproducible randomized order reduces systematic warm-up/order effects.
    random.Random(20261211).shuffle(run_items)
    order_by_id = {item["observation_id"]: index + 1 for index, item in enumerate(run_items)}
    for row in manifest_rows:
        row["run_order"] = order_by_id[row["observation_id"]]

    fields = list(manifest_rows[0]) if manifest_rows else []
    manifest_path = output_dir / "geometry_manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(sorted(manifest_rows, key=lambda row: row["run_order"]))

    print(f"Generated {len(COMPOSITIONS) * len(TARGET_LENGTHS_MM)} SVG geometries in {output_dir}")
    print(f"Prepared {len(manifest_rows)} timed-run rows ({repeats} repeats per geometry).")
    print(f"Run order is reproducibly shuffled (seed 20261211).")
    print(f"Manifest: {manifest_path}")
    print(f"Machine condition: {machine_power_w}W_OPT_{opt_condition} (Vector Optimization and JcT both {opt_condition}).")
    print(f"Material profile: {material}, {thickness_mm:g} mm; blue cut: {driver_power_pct:g}% power, driver speed {driver_speed_value:g}, {ppi} PPI.")
    print(f"Nominal calibration speed label: {NOMINAL_SPEED_PCT}%; this is distinct from the driver speed value.")
    print("No estimator coefficients or production runtime paths were changed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEATS)
    parser.add_argument("--machine-power", type=int, choices=(60, 100), default=DEFAULT_MACHINE_POWER_W)
    parser.add_argument("--opt", choices=("ON", "OFF"), default=DEFAULT_OPT_CONDITION)
    parser.add_argument("--material", default=DEFAULT_MATERIAL)
    parser.add_argument("--thickness-mm", type=float, default=DEFAULT_THICKNESS_MM)
    parser.add_argument("--driver-power-pct", type=float)
    parser.add_argument("--driver-speed-value", type=float)
    parser.add_argument("--ppi", type=int)
    args = parser.parse_args()
    generate(args.output_dir, args.repeats, args.machine_power, args.opt, args.material, args.thickness_mm, args.driver_power_pct, args.driver_speed_value, args.ppi)


if __name__ == "__main__":
    main()
