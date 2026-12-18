import csv
import gzip
import json

import pytest

from booking_estimator.machine_cycle_calibration import (
    fit_fill_cycle_models,
    load_dataset,
    load_missing_conditions,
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



def write_gzip_csv(path, fields, rows):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_dataset_fixture(data_dir):
    observations = [
        {
            "source_sheet": "same distance",
            "source_cell": "C4",
            "test_series": "same_distance",
            "operation_type": "vector_cut_test",
            "machine_power_w": "100",
            "jct": "ON",
            "nominal_speed_pct": "100",
            "point_count": "800",
            "segment_count": "400",
            "line_fraction": "1",
            "spline_fraction": "0",
            "nominal_distance_mm": "20000",
            "fill_area_mm2": "",
            "scan_direction": "",
            "duration_s": "421",
            "timing_scope": "complete_machine_cycle",
        },
        {
            "source_sheet": "same distance",
            "source_cell": "N4",
            "test_series": "same_distance",
            "operation_type": "vector_cut_test",
            "machine_power_w": "100",
            "jct": "ON",
            "nominal_speed_pct": "50",
            "point_count": "1600",
            "segment_count": "800",
            "line_fraction": "0.5",
            "spline_fraction": "0.5",
            "nominal_distance_mm": "20000",
            "fill_area_mm2": "",
            "scan_direction": "",
            "duration_s": "1625",
            "timing_scope": "complete_machine_cycle",
        },
    ]
    missing = [
        {
            "source_sheet": "same distance",
            "source_cell": "N18",
            "test_series": "same_distance_1600pt_50pct",
            "operation_type": "vector_cut_test",
            "machine_power_w": "100",
            "jct": "ON",
            "nominal_speed_pct": "50",
            "point_count": "1600",
            "segment_count": "800",
            "line_fraction": "0.75",
            "spline_fraction": "0.25",
            "nominal_distance_mm": "20000",
            "fill_area_mm2": "",
            "scan_direction": "",
            "timing_scope": "complete_machine_cycle",
            "quality_flag": "",
        }
    ]
    profiles = [
        {
            "material_code": "CB1",
            "color": "Blue",
            "machine_power_w": "100",
            "jct": "ON",
            "profile_speed_value": "70.0",
            "profile_speed_unit": "percent",
            "source_sheet": "Speed per color per material",
            "source_cell": "B3",
        }
    ]

    write_gzip_csv(
        data_dir / "machine_cycle_observations.csv.gz",
        list(observations[0]),
        observations,
    )
    write_gzip_csv(
        data_dir / "missing_conditions.csv.gz",
        list(missing[0]),
        missing,
    )
    write_gzip_csv(
        data_dir / "material_color_speed_profiles.csv.gz",
        list(profiles[0]),
        profiles,
    )
    manifest = {
        "dataset_status": "provisional",
        "timing_scope": "complete_machine_cycle",
        "planned_condition_rows": 3,
        "observation_rows": 2,
        "measured_observations": 2,
        "missing_observations": 1,
        "material_color_profile_rows": 1,
    }
    (data_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return manifest


def test_load_dataset_keeps_missing_conditions_separate_and_checks_counts(tmp_path):
    write_dataset_fixture(tmp_path)

    dataset = load_dataset(tmp_path)

    assert len(dataset["observations"]) == 2
    assert len(dataset["missing_conditions"]) == 1
    assert "duration_s" not in dataset["missing_conditions"][0]
    assert len(dataset["speed_profiles"]) == 1
    assert dataset["speed_profiles"][0]["profile_speed_value"] == 70.0
    assert dataset["speed_profiles"][0]["profile_speed_unit"] == "percent"
    assert dataset["observations"][1]["duration_s"] == 1625.0


def test_load_dataset_rejects_manifest_count_mismatch(tmp_path):
    manifest = write_dataset_fixture(tmp_path)
    manifest["missing_observations"] = 2
    manifest["planned_condition_rows"] = 4
    (tmp_path / "dataset_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Dataset count mismatch"):
        load_dataset(tmp_path)


def test_load_dataset_rejects_non_percent_profile_units(tmp_path):
    write_dataset_fixture(tmp_path)
    profile_path = tmp_path / "material_color_speed_profiles.csv.gz"
    write_gzip_csv(
        profile_path,
        [
            "material_code", "color", "machine_power_w", "jct",
            "profile_speed_value", "profile_speed_unit", "source_sheet", "source_cell",
        ],
        [{
            "material_code": "CB1",
            "color": "Blue",
            "machine_power_w": "100",
            "jct": "ON",
            "profile_speed_value": "70",
            "profile_speed_unit": "unknown",
            "source_sheet": "Speed per color per material",
            "source_cell": "B3",
        }],
    )

    with pytest.raises(ValueError, match="profile_speed_unit='percent'"):
        load_dataset(tmp_path)


def test_invalid_numeric_observation_is_not_silently_treated_as_missing(tmp_path):
    path = tmp_path / "obs.csv"
    write_csv(
        path,
        ["timing_scope", "duration_s", "test_series", "operation_type"],
        [{
            "timing_scope": "complete_machine_cycle",
            "duration_s": "not-a-number",
            "test_series": "same_distance",
            "operation_type": "vector_cut_test",
        }],
    )

    with pytest.raises(ValueError, match="Invalid duration_s"):
        load_observations(path)


def test_missing_conditions_rejects_a_duration_column(tmp_path):
    path = tmp_path / "missing.csv"
    write_csv(
        path,
        ["source_sheet", "source_cell", "timing_scope", "test_series",
         "operation_type", "duration_s"],
        [{
            "source_sheet": "same distance",
            "source_cell": "N18",
            "timing_scope": "complete_machine_cycle",
            "test_series": "same_distance",
            "operation_type": "vector_cut_test",
            "duration_s": "",
        }],
    )

    with pytest.raises(ValueError, match="must not contain a duration_s column"):
        load_missing_conditions(path)

def test_load_dataset_accepts_provisional_60w_only_status(tmp_path):
    manifest = write_dataset_fixture(tmp_path)
    manifest["dataset_status"] = "provisional_60w_only"
    (tmp_path / "dataset_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    dataset = load_dataset(tmp_path)

    assert dataset["manifest"]["dataset_status"] == "provisional_60w_only"
    assert len(dataset["observations"]) == 2
