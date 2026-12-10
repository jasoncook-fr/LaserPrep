import csv

from booking_estimator.machine_cycle_calibration import (
    fit_fill_cycle_models,
    load_observations,
    load_speed_profiles,
    summarize_observations,
)


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_missing_duration_is_not_zero_and_bad_distance_is_excluded(tmp_path):
    path = tmp_path / "obs.csv"
    fields = [
        "record_id", "timing_scope", "duration_s", "test_series", "operation_type",
        "machine_power_w", "jct", "nominal_speed_pct", "point_count", "segment_count",
        "line_fraction", "spline_fraction", "nominal_distance_mm", "fill_area_mm2",
        "scan_direction",
    ]
    write_csv(path, fields, [
        dict(record_id="a", timing_scope="complete_machine_cycle", duration_s="120",
             test_series="same_distance", operation_type="vector_cut_test",
             machine_power_w="100", jct="ON", nominal_speed_pct="100", point_count="800",
             segment_count="400", line_fraction="1", spline_fraction="0",
             nominal_distance_mm="20000"),
        dict(record_id="b", timing_scope="complete_machine_cycle", duration_s="",
             test_series="same_distance", operation_type="vector_cut_test",
             machine_power_w="100", jct="ON", nominal_speed_pct="100", point_count="800",
             segment_count="400", line_fraction="1", spline_fraction="0",
             nominal_distance_mm="20000"),
        dict(record_id="c", timing_scope="complete_machine_cycle", duration_s="200",
             test_series="bad_distance_test", operation_type="vector_cut_test",
             machine_power_w="100", jct="ON", nominal_speed_pct="100", point_count="800",
             segment_count="400", line_fraction="1", spline_fraction="0",
             nominal_distance_mm="20000"),
    ])
    records = load_observations(path)
    assert records[1]["duration_s"] is None
    assert len(summarize_observations(records)) == 1
    assert len(summarize_observations(records, include_exploratory=True)) == 2


def test_fill_fit_is_explicitly_complete_cycle(tmp_path):
    path = tmp_path / "obs.csv"
    fields = [
        "record_id", "timing_scope", "duration_s", "test_series", "operation_type",
        "machine_power_w", "jct", "nominal_speed_pct", "point_count", "segment_count",
        "line_fraction", "spline_fraction", "nominal_distance_mm", "fill_area_mm2",
        "scan_direction",
    ]
    base = dict(
        timing_scope="complete_machine_cycle", test_series="filled",
        operation_type="filled_engraving", machine_power_w="100", jct="",
        nominal_speed_pct="100", scan_direction="normal",
    )
    rows = [
        dict(base, record_id=str(i), duration_s=str(t), fill_area_mm2=str(a))
        for i, (a, t) in enumerate([(1000, 50), (4500, 104), (9000, 174)])
    ]
    write_csv(path, fields, rows)
    fits = fit_fill_cycle_models(load_observations(path))
    assert len(fits) == 1
    assert fits[0]["n"] == 3
    assert fits[0]["timing_scope"] == "complete_machine_cycle"
    assert "complete-cycle" in fits[0]["interpretation"]


def test_profile_speed_unit_is_not_inferred(tmp_path):
    path = tmp_path / "profiles.csv"
    write_csv(
        path, ["profile_speed_value", "profile_speed_unit"],
        [{"profile_speed_value": "70", "profile_speed_unit": "unknown"}],
    )
    assert load_speed_profiles(path)[0]["profile_speed_unit"] == "unknown"


def test_compressed_observation_and_profile_files(tmp_path):
    import gzip

    observation_path = tmp_path / "observations.csv.gz"
    fields = [
        "timing_scope", "duration_s", "test_series", "operation_type",
        "machine_power_w", "nominal_speed_pct", "fill_area_mm2", "scan_direction",
    ]
    with gzip.open(observation_path, "wt", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({
            "timing_scope": "complete_machine_cycle", "duration_s": "42",
            "test_series": "filled_engraving_100pct", "operation_type": "filled_engraving",
            "machine_power_w": "100", "nominal_speed_pct": "100",
            "fill_area_mm2": "1000", "scan_direction": "normal",
        })
    assert load_observations(observation_path)[0]["duration_s"] == 42

    profile_path = tmp_path / "profiles.csv.gz"
    with gzip.open(profile_path, "wt", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["profile_speed_value", "profile_speed_unit"])
        writer.writeheader()
        writer.writerow({"profile_speed_value": "70", "profile_speed_unit": "unknown"})
    assert load_speed_profiles(profile_path)[0]["profile_speed_unit"] == "unknown"
