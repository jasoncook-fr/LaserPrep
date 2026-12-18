import math

from booking_estimator.fill_measurement import measure_filled_area
from booking_estimator.path_parser import parse_path_data


def area(d, rule="nonzero", tolerance=0.001):
    return measure_filled_area(parse_path_data(d), fill_rule=rule,
                               tolerance_mm=tolerance)


def test_closed_rectangle_area():
    result = area("M0 0 L10 0 L10 5 L0 5 Z")
    assert result["status"] == "measured"
    assert math.isclose(result["area_mm2"], 50.0, abs_tol=1e-8)


def test_open_subpath_is_implicitly_closed_for_fill():
    result = area("M0 0 L10 0 L10 5 L0 5")
    assert result["status"] == "measured"
    assert math.isclose(result["area_mm2"], 50.0, abs_tol=1e-8)


def test_evenodd_hole():
    d = ("M0 0 L10 0 L10 10 L0 10 Z "
         "M2 2 L2 8 L8 8 L8 2 Z")
    result = area(d, "evenodd")
    assert result["status"] == "measured"
    assert math.isclose(result["area_mm2"], 64.0, abs_tol=1e-8)
    assert result["ring_count"] == 2


def test_nonzero_hole_depends_on_contour_orientation():
    opposite = ("M0 0 L10 0 L10 10 L0 10 Z "
                "M2 2 L2 8 L8 8 L8 2 Z")
    same = ("M0 0 L10 0 L10 10 L0 10 Z "
            "M2 2 L8 2 L8 8 L2 8 Z")
    assert math.isclose(area(opposite)["area_mm2"], 64.0, abs_tol=1e-8)
    assert math.isclose(area(same)["area_mm2"], 100.0, abs_tol=1e-8)


def test_disjoint_rings_both_contribute_regardless_of_orientation():
    d = ("M0 0 L2 0 L2 2 L0 2 Z "
         "M5 0 L5 2 L7 2 L7 0 Z")
    result = area(d, "nonzero")
    assert result["status"] == "measured"
    assert math.isclose(result["area_mm2"], 8.0, abs_tol=1e-8)


def test_quadratic_curve_area_is_approximated_with_tolerance():
    d = "M0 0 Q5 10 10 0 L0 0 Z"
    result = area(d, tolerance=0.001)
    assert result["status"] == "measured"
    assert math.isclose(result["area_mm2"], 100/3, rel_tol=2e-4)


def test_cubic_curve_area_is_measured():
    d = "M0 0 C0 10 10 10 10 0 L0 0 Z"
    result = area(d, tolerance=0.001)
    assert result["status"] == "measured"
    assert math.isclose(result["area_mm2"], 60.0, rel_tol=2e-4)


def test_self_intersecting_contour_is_unresolved():
    result = area("M0 0 L10 10 L0 10 L10 0 Z")
    assert result["status"] == "unresolved"
    assert result["area_mm2"] is None
    assert "Self-intersecting" in result["diagnostic"]


def test_intersecting_compound_contours_are_unresolved():
    d = ("M0 0 L6 0 L6 6 L0 6 Z "
         "M3 -1 L7 -1 L7 3 L3 3 Z")
    result = area(d, "evenodd")
    assert result["status"] == "unresolved"
    assert "Intersecting compound" in result["diagnostic"]


def test_invalid_fill_rule_is_unresolved():
    result = area("M0 0 L1 0 L1 1 Z", "unknown")
    assert result["status"] == "unresolved"
    assert result["area_mm2"] is None


def test_nonpositive_tolerance_rejected():
    import pytest
    with pytest.raises(ValueError, match="positive finite"):
        measure_filled_area([], tolerance_mm=0)


def test_distinct_subpaths_with_coincident_endpoints_remain_separate():
    result = area("M0 0 L4 0 L4 4 L0 4 Z M0 0 L2 0 L2 2 L0 2 Z")
    assert result["status"] == "measured"
    assert result["ring_count"] == 2
    assert math.isclose(result["area_mm2"], 16.0, abs_tol=1e-8)
