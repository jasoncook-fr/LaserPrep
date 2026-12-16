import csv
import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "tools" / "generate_distance_scaling_geometries.py"
SPEC = importlib.util.spec_from_file_location("generate_distance_scaling_geometries", MODULE_PATH)
GENERATOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = GENERATOR
SPEC.loader.exec_module(GENERATOR)


def test_each_geometry_has_400_segments_and_target_length():
    for composition in GENERATOR.COMPOSITIONS:
        for target in GENERATOR.TARGET_LENGTHS_MM:
            segments = GENERATOR.build_segments(composition, target)
            metrics = GENERATOR.measure_segments(segments)
            assert len(segments) == 400
            assert abs(metrics["measured_path_length_mm"] - target) < 0.01
            assert metrics["line_segments"] + metrics["spline_segments"] == 400
            if composition == "line":
                assert metrics["line_segments"] == 400
                assert metrics["spline_segments"] == 0
                assert metrics["line_fraction"] == 1.0
            elif composition == "spline":
                assert metrics["line_segments"] == 0
                assert metrics["spline_segments"] == 400
                assert metrics["spline_fraction"] == 1.0
            else:
                assert metrics["line_segments"] == 200
                assert metrics["spline_segments"] == 200
                assert 0.48 <= metrics["line_fraction"] <= 0.52
                assert 0.48 <= metrics["spline_fraction"] <= 0.52


def test_generated_geometry_fits_inside_physical_bed():
    for composition in GENERATOR.COMPOSITIONS:
        segments = GENERATOR.build_segments(composition, 20000.0)
        points = []
        for segment in segments:
            points.extend([segment.start, segment.end])
            if segment.kind == "C":
                points.extend([segment.control1, segment.control2])
        width = max(p[0] for p in points) - min(p[0] for p in points)
        height = max(p[1] for p in points) - min(p[1] for p in points)
        assert width <= GENERATOR.PAGE_WIDTH_MM - 2 * GENERATOR.PAGE_MARGIN_MM
        assert height <= GENERATOR.PAGE_HEIGHT_MM - 2 * GENERATOR.PAGE_MARGIN_MM


def test_svg_uses_blue_cut_layer_and_point_based_viewbox(tmp_path):
    segments = GENERATOR.build_segments("mixed", 5000.0)
    path = tmp_path / "test.svg"
    GENERATOR.write_svg(segments, path, "test")
    root = ET.parse(path).getroot()
    assert root.attrib["width"] == "1000mm"
    assert root.attrib["height"] == "600mm"
    viewbox = [float(value) for value in root.attrib["viewBox"].split()]
    assert abs(viewbox[2] - 1000 * 72 / 25.4) < 1e-5
    assert abs(viewbox[3] - 600 * 72 / 25.4) < 1e-5
    ns = {"svg": GENERATOR.SVG_NS, "ink": GENERATOR.INKSCAPE_NS}
    layer = root.find("svg:g", ns)
    assert layer.attrib[f"{{{GENERATOR.INKSCAPE_NS}}}label"] == "BLUE - CUT TEST"
    element = layer.find("svg:path", ns)
    assert element.attrib["stroke"] == "#0000FF"
    assert element.attrib["fill"] == "none"
    data = element.attrib["d"]
    assert data.count(" L ") == 200
    assert data.count(" C ") == 200


def test_manifest_contains_randomized_repetition_rows_and_locked_settings(tmp_path):
    GENERATOR.generate(tmp_path, repeats=2)
    manifest_path = tmp_path / "geometry_manifest.csv"
    with manifest_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 18
    assert len({row["observation_id"] for row in rows}) == 18
    assert sorted(int(row["run_order"]) for row in rows) == list(range(1, 19))
    assert {row["machine_power_w"] for row in rows} == {"100"}
    assert {row["opt_condition"] for row in rows} == {"ON"}
    assert {row["nominal_speed_pct"] for row in rows} == {"100"}\n    assert {row["material"] for row in rows} == {"CB_2mm"}\n    assert {row["thickness_mm"] for row in rows} == {"2"}\n    assert {row["driver_power_pct"] for row in rows} == {"50"}\n    assert {row["driver_speed_value"] for row in rows} == {"90"}\n    assert {row["ppi"] for row in rows} == {"500"}
    assert {row["point_count"] for row in rows} == {"800"}
    assert {row["segment_count"] for row in rows} == {"400"}
    assert {row["timing_scope"] for row in rows} == {"complete_machine_cycle"}
    assert all(not row["duration_s"] for row in rows)
    assert len(list(tmp_path.glob("*.svg"))) == 9



def test_generator_supports_exactly_four_machine_conditions(tmp_path):
    for power, opt in ((60, "ON"), (60, "OFF"), (100, "ON"), (100, "OFF")):
        output = tmp_path / f"{power}W_OPT_{opt}"
        GENERATOR.generate(
            output,
            repeats=1,
            machine_power_w=power,
            opt_condition=opt,
        )
        with (output / "geometry_manifest.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        assert {row["machine_power_w"] for row in rows} == {str(power)}
        assert {row["opt_condition"] for row in rows} == {opt}\n        expected = GENERATOR.DRIVER_PROFILE_BY_MACHINE[power]\n        assert {row["driver_power_pct"] for row in rows} == {str(expected["driver_power_pct"]).removesuffix(".0")}\n        assert {row["driver_speed_value"] for row in rows} == {str(expected["driver_speed_value"]).removesuffix(".0")}\n        assert {row["ppi"] for row in rows} == {str(expected["ppi"])}

    try:
        GENERATOR.generate(tmp_path / "invalid", machine_power_w=80)
    except ValueError as exc:
        assert "60W or 100W" in str(exc)
    else:
        raise AssertionError("Expected unsupported machine power to be rejected")
