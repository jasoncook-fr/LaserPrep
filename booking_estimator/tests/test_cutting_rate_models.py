import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "tools" / "analyze_cutting_rate_models.py"
SPEC = importlib.util.spec_from_file_location("analyze_cutting_rate_models", MODULE_PATH)
ANALYSIS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ANALYSIS)

analyze = ANALYSIS.analyze
fit_linear = ANALYSIS.fit_linear




def _row(series, duration, *, points=800, line=1.0, spline=0.0,
         machine=100, jct="ON", speed=100.0, distance=20000.0,
         quality_flag=""):
    return {
        "test_series": series,
        "operation_type": "vector_cut_test",
        "duration_s": duration,
        "machine_power_w": machine,
        "jct": jct,
        "nominal_speed_pct": speed,
        "point_count": points,
        "segment_count": points // 2,
        "line_fraction": line,
        "spline_fraction": spline,
        "nominal_distance_mm": distance,
        "quality_flag": quality_flag,
    }


def test_fit_linear_recovers_simple_line():
    fit = fit_linear([0.0, 0.5, 1.0], [100.0, 150.0, 200.0])
    assert fit is not None
    assert fit["intercept_pure_line_cycle_s"] == 100.0
    assert fit["slope_s_per_spline_fraction"] == 100.0
    assert fit["predicted_pure_spline_cycle_s"] == 200.0
    assert fit["r_squared"] == 1.0


def test_analysis_reports_same_distance_and_legacy_comparisons():
    rows = [
        _row("same_distance_800pt_100pct", 100, points=800, line=1, spline=0),
        _row("same_distance_800pt_100pct", 150, points=800, line=0.5, spline=0.5),
        _row("same_distance_800pt_100pct", 200, points=800, line=0, spline=1),
        _row("same_distance_1600pt_100pct", 120, points=1600, line=1, spline=0),
        _row("same_distance_1600pt_100pct", 180, points=1600, line=0.5, spline=0.5),
        _row("same_distance_1600pt_100pct", 240, points=1600, line=0, spline=1),
    ]
    rows.extend(
        _row("bad_distance_800pt_100pct", 100 + i * 10, distance=20000 + i * 5000,
             line=1 - i * 0.25, spline=i * 0.25, points=800)
        for i in range(5)
    )
    result = analyze(rows, speed_pct=100.0)
    assert result["same_distance_selected"] == 6
    assert result["bad_distance_100pct_800pt_selected"] == 5
    assert len(result["model_rows"]) == 4
    assert len(result["point_count_rows"]) == 3
    assert len(result["rate_rows"]) == 2


def test_corrected_observation_has_sensitivity_fit():
    rows = [
        _row("same_distance_1600pt_100pct", 100, points=1600, line=1, spline=0),
        _row("same_distance_1600pt_100pct", 150, points=1600, line=0.5, spline=0.5),
        _row("same_distance_1600pt_100pct", 1625, points=1600, line=0, spline=1,
             quality_flag="user_confirmed_correction"),
    ]
    result = analyze(rows, speed_pct=100.0)
    variants = {row["fit_variant"] for row in result["model_rows"]}
    assert variants == {
        "including_all_measured",
        "excluding_user_confirmed_correction",
    }
    assert result["corrected_observations_in_same_distance"] == 1
