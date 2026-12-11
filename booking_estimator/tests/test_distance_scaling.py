import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "tools" / "analyze_distance_scaling.py"
SPEC = importlib.util.spec_from_file_location("analyze_distance_scaling", MODULE_PATH)
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


def _row(length, duration, *, repeat=1, composition=(1.0, 0.0), points=800):
    return {
        "observation_id": f"obs-{length}-{repeat}",
        "machine_power_w": 100.0,
        "opt_condition": "ON",
        "nominal_speed_pct": 100.0,
        "timing_scope": "complete_machine_cycle",
        "duration_s": duration,
        "target_path_length_mm": length,
        "measured_path_length_mm": length,
        "line_fraction": composition[0],
        "spline_fraction": composition[1],
        "point_count": points,
        "segment_count": points // 2,
        "geometry_id": f"geometry-{length}",
        "repeat_index": repeat,
        "material": "",
        "thickness_mm": None,
    }


def test_affine_fit_recovers_fixed_component_and_rate():
    fit = MODEL.fit_affine([5000.0, 10000.0, 20000.0],
                           [220.0, 320.0, 520.0])
    assert abs(fit["intercept_s"] - 120.0) < 1e-9
    assert abs(fit["slope_s_per_mm"] - 0.02) < 1e-12


def test_proportional_fit_is_constrained_to_origin():
    fit = MODEL.fit_proportional([5000.0, 10000.0], [100.0, 200.0])
    assert fit["intercept_s"] == 0.0
    assert fit["slope_s_per_mm"] == 0.02


def test_analysis_holds_out_whole_length_levels():
    rows = []
    for length in (5000.0, 10000.0, 20000.0):
        for repeat in (1, 2):
            rows.append(_row(length, 120.0 + 0.02 * length, repeat=repeat))
    conditions, models, predictions = MODEL.analyze(rows)
    assert len(conditions) == 1
    assert len(models) == 2
    assert all(row["held_out_length_levels_scored"] == 3 for row in models)
    affine = next(row for row in models if row["model"] == "affine")
    assert affine["leave_one_length_out_mae_s"] < 1e-8
    assert len([row for row in predictions if row["model"] == "affine"]) == 3


def test_different_point_counts_are_not_pooled():
    rows = [
        _row(5000.0, 200.0, points=800),
        _row(10000.0, 300.0, points=800),
        _row(20000.0, 500.0, points=800),
        _row(5000.0, 210.0, points=1600),
        _row(10000.0, 310.0, points=1600),
        _row(20000.0, 510.0, points=1600),
    ]
    conditions, _, _ = MODEL.analyze(rows)
    assert len(conditions) == 2


def test_loader_rejects_non_complete_cycle_timing(tmp_path):
    path = tmp_path / "observations.csv"
    path.write_text(
        "observation_id,machine_power_w,opt_condition,nominal_speed_pct,timing_scope,duration_s,"
        "target_path_length_mm,measured_path_length_mm,line_fraction,spline_fraction,"
        "point_count,segment_count,geometry_id,repeat_index\n"
        "x,100,ON,100,laser_on_only,100,5000,5000,1,0,800,400,g1,1\n",
        encoding="utf-8",
    )
    try:
        MODEL.load_and_validate(path)
    except ValueError as exc:
        assert "timing_scope" in str(exc)
    else:
        raise AssertionError("Expected validation failure")


def test_loader_retains_missing_duration_as_unmeasured(tmp_path):
    path = tmp_path / "observations.csv"
    path.write_text(
        "observation_id,machine_power_w,opt_condition,nominal_speed_pct,timing_scope,duration_s,"
        "target_path_length_mm,measured_path_length_mm,line_fraction,spline_fraction,"
        "point_count,segment_count,geometry_id,repeat_index,quality_flag,notes\n"
        "x,100,ON,100,complete_machine_cycle,,5000,5000,1,0,800,400,g1,1,interrupted,Run stopped\n",
        encoding="utf-8",
    )
    rows = MODEL.load_and_validate(path)
    assert len(rows) == 1
    assert rows[0]["duration_s"] is None
    conditions, models, predictions = MODEL.analyze(rows)
    assert conditions == []
    assert models == []
    assert predictions == []



def test_loader_accepts_only_the_four_supported_machine_conditions(tmp_path):
    path = tmp_path / "conditions.csv"
    header = (
        "observation_id,machine_power_w,opt_condition,nominal_speed_pct,timing_scope,duration_s,"
        "target_path_length_mm,measured_path_length_mm,line_fraction,spline_fraction,"
        "point_count,segment_count,geometry_id,repeat_index\\n"
    )
    for power, opt in ((60, "ON"), (60, "OFF"), (100, "ON"), (100, "OFF")):
        row = f"x{power}{opt},{power},{opt},100,complete_machine_cycle,,5000,5000,1,0,800,400,g1,1\\n"
        path.write_text(header + row, encoding="utf-8")
        records = MODEL.load_and_validate(path)
        assert len(records) == 1
        assert records[0]["machine_power_w"] == float(power)
        assert records[0]["opt_condition"] == opt

    path.write_text(
        header + "bad,80,ON,100,complete_machine_cycle,,5000,5000,1,0,800,400,g1,1\\n",
        encoding="utf-8",
    )
    try:
        MODEL.load_and_validate(path)
    except ValueError as exc:
        assert "machine_power_w must be 60 or 100" in str(exc)
    else:
        raise AssertionError("Expected unsupported machine power to be rejected")
