from booking_estimator.machine_cycle_audit import (
    composition_outliers, cross_speed_pairs, exact_cross_speed_matches,
)

def _row(speed, duration, *, line=1.0, jct="ON", source="N1"):
    return {
        "operation_type": "vector_cut_test", "machine_power_w": 100.0,
        "jct": jct, "nominal_speed_pct": speed, "point_count": 800.0,
        "segment_count": 400.0, "line_fraction": line, "spline_fraction": 1.0-line,
        "nominal_distance_mm": 20000.0, "duration_s": duration,
        "test_series": "same_distance_800pt", "source_sheet": "same distance",
        "source_cell": source,
    }

def test_cross_speed_pairs_match_only_when_other_conditions_match():
    rows = [_row(50.0, 420.0, source="A1"), _row(100.0, 420.0, source="A2"),
            _row(100.0, 500.0, line=0.5, source="A3")]
    pairs = cross_speed_pairs(rows)
    assert len(pairs) == 1
    assert pairs[0]["exact_same_duration"] is True
    assert pairs[0]["duration_delta_higher_minus_lower_s"] == 0

def test_exact_cross_speed_matches_are_a_subset():
    rows = [_row(50.0, 420.0), _row(100.0, 420.0)]
    assert len(exact_cross_speed_matches(cross_speed_pairs(rows))) == 1

def test_composition_screen_flags_extreme_value_without_mutating_input():
    rows = [_row(100.0, 500.0, line=0.0, source="B1"),
            _row(100.0, 510.0, line=0.25, source="B2"),
            _row(100.0, 520.0, line=0.5, source="B3"),
            _row(100.0, 530.0, line=0.75, source="B4"),
            _row(100.0, 1600.0, line=1.0, source="B5")]
    original = [dict(row) for row in rows]
    flags = composition_outliers(rows)
    assert len(flags) == 1
    assert flags[0]["source"] == "same distance!B5"
    assert flags[0]["duration_s"] == 1600.0
    assert rows == original

def test_outlier_screen_skips_groups_with_zero_mad():
    rows = [_row(100.0, 500.0, line=0.0), _row(100.0, 500.0, line=0.25),
            _row(100.0, 500.0, line=0.5), _row(100.0, 500.0, line=0.75)]
    assert composition_outliers(rows) == []


def test_filled_engraving_pairs_match_fill_area_and_scan_direction():
    rows = []
    for area in (1000.0, 2000.0):
        for direction in ("normal", "left_to_right"):
            for speed, duration in ((50.0, area / 10), (100.0, area / 20)):
                row = _row(speed, duration, source=f"{area}-{direction}-{speed}")
                row["operation_type"] = "filled_engraving"
                row["fill_area_mm2"] = area
                row["scan_direction"] = direction
                row["line_fraction"] = None
                row["spline_fraction"] = None
                row["nominal_distance_mm"] = None
                row["segment_count"] = None
                rows.append(row)

    pairs = cross_speed_pairs(rows)
    assert len(pairs) == 4
    assert {(pair["fill_area_mm2"], pair["scan_direction"]) for pair in pairs} == {
        (1000.0, "normal"), (1000.0, "left_to_right"),
        (2000.0, "normal"), (2000.0, "left_to_right"),
    }
