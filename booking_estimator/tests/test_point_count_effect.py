from pathlib import Path
import sys

# Make the repository root importable when pytest is launched from a subdirectory.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.benchmark_point_count_effect import analyze

def row(machine=60, jct="ON", line=1.0, spline=0.0, points=800,
        segments=400, duration=100.0, quality=""):
    return {
        "duration_s": duration,
        "test_series": "same_distance_controlled",
        "operation_type": "vector_cut_test",
        "nominal_distance_mm": 20000.0,
        "nominal_speed_pct": 100.0,
        "machine_power_w": machine,
        "jct": jct,
        "line_fraction": line,
        "spline_fraction": spline,
        "point_count": points,
        "segment_count": segments,
        "quality_flag": quality,
        "timing_scope": "complete_machine_cycle",
    }


def test_matches_geometry_density_and_calculates_change():
    result = analyze([
        row(points=800, segments=400, duration=100),
        row(points=1600, segments=800, duration=150),
    ])
    assert result["selected_observations"] == 2
    assert result["matched_pairs"] == 1
    pair = result["pairs"][0]
    assert pair["ratio"] == 1.5
    assert pair["change_pct"] == 50.0
    assert result["all_summary"][0]["n_pairs"] == 1


def test_corrected_pair_is_kept_then_excluded_in_sensitivity():
    result = analyze([
        row(points=800, segments=400, duration=100),
        row(points=1600, segments=800, duration=1625,
            quality="user_confirmed_correction"),
    ])
    assert result["matched_pairs"] == 1
    assert result["corrected_pairs"] == 1
    assert result["all_summary"][0]["n_pairs"] == 1
    assert result["sensitivity_summary"] == []


def test_filters_out_non_reference_or_wrong_speed_conditions():
    result = analyze([
        row(points=800, segments=400, duration=100),
        row(points=1600, segments=800, duration=150),
        {**row(points=800, segments=400), "nominal_distance_mm": 10000.0},
        {**row(points=1600, segments=800), "nominal_speed_pct": 50.0},
        {**row(points=800, segments=400), "test_series": "bad_distance_series"},
    ])
    assert result["selected_observations"] == 2
    assert result["matched_pairs"] == 1


def test_keeps_machine_conditions_and_compositions_separate():
    result = analyze([
        row(machine=60, jct="ON", line=1.0, spline=0.0, points=800, duration=100),
        row(machine=60, jct="ON", line=1.0, spline=0.0, points=1600, segments=800, duration=120),
        row(machine=100, jct="OFF", line=0.0, spline=1.0, points=800, segments=400, duration=200),
        row(machine=100, jct="OFF", line=0.0, spline=1.0, points=1600, segments=800, duration=260),
    ])
    assert len(result["all_summary"]) == 2
    assert {(r["machine_power_w"], r["jct"]) for r in result["all_summary"]} == {
        (60, "ON"), (100, "OFF")
    }
