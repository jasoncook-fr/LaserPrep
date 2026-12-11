import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "tools" / "benchmark_cutting_composition_models.py"
SPEC = importlib.util.spec_from_file_location("benchmark_cutting_composition_models", MODULE_PATH)
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)

benchmark = MODEL.benchmark
fit_linear = MODEL.fit_linear


def _row(spline, duration, *, points=800, quality_flag="", distance=20000.0,
         series="same_distance_800pt_100pct"):
    return {
        "test_series": series,
        "operation_type": "vector_cut_test",
        "duration_s": duration,
        "machine_power_w": 100.0,
        "jct": "ON",
        "nominal_speed_pct": 100.0,
        "point_count": points,
        "segment_count": points // 2,
        "line_fraction": 1.0 - spline,
        "spline_fraction": spline,
        "nominal_distance_mm": distance,
        "quality_flag": quality_flag,
    }


def test_fit_linear_recovers_composition_endpoints():
    fit = fit_linear([0.0, 0.25, 0.5, 0.75, 1.0],
                     [100.0, 125.0, 150.0, 175.0, 200.0])
    assert fit is not None
    assert fit["intercept_line_cycle_s"] == 100.0
    assert fit["predicted_spline_cycle_s"] == 200.0
    assert fit["slope_s_per_spline_fraction"] == 100.0
    assert fit["r_squared"] == 1.0


def test_benchmark_runs_grouped_loo_and_correction_sensitivity():
    rows = [
        _row(0.0, 100.0),
        _row(0.25, 125.0),
        _row(0.5, 150.0),
        _row(0.75, 175.0),
        _row(1.0, 200.0, quality_flag="user_confirmed_correction"),
        _row(0.5, 999.0, distance=15000.0),
    ]
    result = benchmark(rows, speed_pct=100.0)
    assert result["selected_observations"] == 5
    assert result["group_count"] == 1
    assert result["excluded_counts"]["not_reference_distance"] == 1
    assert len(result["summary_rows"]) == 2

    variants = {row["fit_variant"]: row for row in result["summary_rows"]}
    assert variants["including_all_measured"]["n_observations"] == 5
    assert variants["excluding_user_confirmed_correction"]["n_observations"] == 4
    assert variants["including_all_measured"]["linear_slope_s_per_spline_fraction"] == 100.0
    assert variants["including_all_measured"]["linear_loo_mae_s"] < 1e-9
    assert len(result["prediction_rows"]) == 9
