"""Known-geometry SVG fixtures validating normalized filled-area measurement."""
import math
from pathlib import Path

import pytest

from booking_estimator.geometry_measurement import analyze_svg_geometry

FIXTURES = Path(__file__).parent / "fixtures" / "filled_area_validation"


@pytest.mark.parametrize(
    ("filename", "expected_area", "relative_tolerance"),
    [
        ("rectangle.svg", 12.0, 1e-8),
        ("circle.svg", 4 * math.pi, 7e-3),
        ("compound_hole.svg", 64.0, 1e-8),
        ("transformed_rectangle.svg", 72.0, 1e-8),
        ("cubic_curve.svg", 60.0, 2e-3),
    ],
)
def test_known_filled_area_fixtures(filename, expected_area, relative_tolerance):
    source = (FIXTURES / filename).read_text(encoding="utf-8")
    result = analyze_svg_geometry(source)
    assert result["coverage_status"] == "complete"
    assert result["measured_element_count"] == 1
    element = result["elements"][0]
    assert element["fill_area_status"] == "measured"
    assert math.isclose(
        element["fill_area_mm2"], expected_area, rel_tol=relative_tolerance
    )


def test_stroke_length_and_fill_area_are_separate_for_curve_fixture():
    source = (FIXTURES / "cubic_curve.svg").read_text(encoding="utf-8")
    element = analyze_svg_geometry(source)["elements"][0]
    assert math.isclose(element["fill_area_mm2"], 60.0, rel_tol=2e-3)
    assert element["length_mm"] > 10.0
    assert element["fill_area_mm2"] != element["length_mm"]
