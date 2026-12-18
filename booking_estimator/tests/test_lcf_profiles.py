import pytest

from booking_estimator.lcf_profiles import (
    DEFAULT_PROFILE, LCF_ROOT, LCFProfileError,
    load_default_profile, load_lcf_profile,
)


def test_default_profile_is_60w_cb2mm_and_channel_values():
    profile = load_default_profile()
    assert profile["machine_power_w"] == 60
    assert profile["profile_filename"] == DEFAULT_PROFILE
    assert profile["channels"][4]["name"] == "blue"
    assert profile["channels"][4]["speed_percent"] == 12.6
    assert profile["channels"][4]["power_percent"] == 100.0
    assert profile["channels"][4]["ppi"] == 500
    assert profile["channels"][0]["name"] == "black"
    assert profile["channels"][0]["speed_percent"] == 81.0


def test_profile_records_source_checksum():
    profile = load_default_profile()
    assert len(profile["profile_sha256"]) == 64
    assert profile["profile_relative_path"].startswith(
        "data/cut_time_calibration/lcf_files/60W/"
    )


def test_loader_rejects_profile_outside_designated_60w_folder(tmp_path):
    outside = tmp_path / "other.lcf"
    outside.write_text("Power=1 2 3 4 5 6 7 8\nSpeed=1 2 3 4 5 6 7 8\nPPI=1 2 3 4 5 6 7 8\n")
    with pytest.raises(LCFProfileError, match="Only profiles inside"):
        load_lcf_profile(outside)


def test_loader_rejects_wrong_array_length():
    fixture = LCF_ROOT / "_temporary_invalid_test_profile.lcf"
    try:
        fixture.write_text("Power=1 2\nSpeed=1 2 3 4 5 6 7 8\nPPI=1 2 3 4 5 6 7 8\n")
        with pytest.raises(LCFProfileError, match="expected 8"):
            load_lcf_profile(fixture)
    finally:
        fixture.unlink(missing_ok=True)
