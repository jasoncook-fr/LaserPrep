import pytest

from booking_estimator.lcf_profiles import (
    DEFAULT_PROFILE, EXPECTED_SECTION, LCF_ROOT, LCFProfileError,
    load_default_profile, load_lcf_profile,
)


def test_default_profile_is_60w_cb2mm_and_channel_values():
    profile = load_default_profile()
    assert profile["machine_power_w"] == 60
    assert profile["profile_filename"] == DEFAULT_PROFILE
    assert profile["section"] == EXPECTED_SECTION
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


def _write_temp_profile(name: str, body: str):
    path = LCF_ROOT / name
    path.write_text(body, encoding="utf-8")
    return path


def test_loader_rejects_profile_outside_designated_60w_folder(tmp_path):
    outside = tmp_path / "other.lcf"
    outside.write_text(
        f"[{EXPECTED_SECTION}]\nPower=1 2 3 4 5 6 7 8\n"
        "Speed=1 2 3 4 5 6 7 8\nPPI=1 2 3 4 5 6 7 8\n"
    )
    with pytest.raises(LCFProfileError, match="Only profiles inside"):
        load_lcf_profile(outside)


def test_loader_rejects_wrong_array_length():
    fixture = _write_temp_profile(
        "_temporary_invalid_test_profile.lcf",
        f"[{EXPECTED_SECTION}]\nPower=1 2\nSpeed=1 2 3 4 5 6 7 8\n"
        "PPI=1 2 3 4 5 6 7 8\n",
    )
    try:
        with pytest.raises(LCFProfileError, match="expected 8"):
            load_lcf_profile(fixture)
    finally:
        fixture.unlink(missing_ok=True)


def test_loader_rejects_missing_or_ambiguous_sections():
    missing = _write_temp_profile(
        "_temporary_missing_section.lcf",
        "[OTHER]\nPower=1 2 3 4 5 6 7 8\n",
    )
    ambiguous = _write_temp_profile(
        "_temporary_ambiguous_section.lcf",
        f"[{EXPECTED_SECTION}]\nPower=1\n[OTHER]\nSpeed=1\n",
    )
    try:
        with pytest.raises(LCFProfileError, match="missing expected section"):
            load_lcf_profile(missing)
        with pytest.raises(LCFProfileError, match="exactly one"):
            load_lcf_profile(ambiguous)
    finally:
        missing.unlink(missing_ok=True)
        ambiguous.unlink(missing_ok=True)


def test_parser_rejects_duplicate_keys_and_keys_outside_sections():
    duplicate = _write_temp_profile(
        "_temporary_duplicate_key.lcf",
        f"[{EXPECTED_SECTION}]\nPower=1\nPower=2\n",
    )
    outside = _write_temp_profile(
        "_temporary_outside_section.lcf",
        "Power=1\n",
    )
    try:
        with pytest.raises(LCFProfileError, match="Duplicate LCF key"):
            load_lcf_profile(duplicate)
        with pytest.raises(LCFProfileError, match="outside a section"):
            load_lcf_profile(outside)
    finally:
        duplicate.unlink(missing_ok=True)
        outside.unlink(missing_ok=True)
