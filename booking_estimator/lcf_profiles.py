"""Read-only loader for the active 60W laser-driver LCF profiles."""
from __future__ import annotations

import hashlib
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
LCF_ROOT = REPOSITORY_ROOT / "data" / "cut_time_calibration" / "lcf_files" / "60W"
DEFAULT_PROFILE = "Carton bois 2mm.lcf"
MACHINE_POWER_W = 60
EXPECTED_SECTION = "iLASER-4000"

CHANNELS = (
    {"index": 1, "name": "black", "hex": "#000000"},
    {"index": 2, "name": "red", "hex": "#ff0000"},
    {"index": 3, "name": "green", "hex": "#00ff00"},
    {"index": 4, "name": "cyan", "hex": "#00ffff"},
    {"index": 5, "name": "blue", "hex": "#0000ff"},
    {"index": 6, "name": "magenta", "hex": "#ff00ff"},
    {"index": 7, "name": "yellow", "hex": "#ffff00"},
    {"index": 8, "name": "orange", "hex": "#ff8000"},
)


class LCFProfileError(ValueError):
    """Raised when an LCF profile is missing or structurally unsafe."""


def _parse_sections(text: str) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current: str | None = None

    for line_number, raw_line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith((";", "#")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            if not section:
                raise LCFProfileError(f"Empty section name on line {line_number}.")
            if section in sections:
                raise LCFProfileError(f"Duplicate LCF section {section!r}.")
            sections[section] = {}
            current = section
            continue
        if "=" not in line:
            raise LCFProfileError(f"Unrecognised LCF line {line_number}: {line!r}")
        if current is None:
            raise LCFProfileError(
                f"LCF key/value appears outside a section on line {line_number}."
            )
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            raise LCFProfileError(f"Empty LCF key on line {line_number}.")
        if key in sections[current]:
            raise LCFProfileError(
                f"Duplicate LCF key {key!r} in section {current!r}."
            )
        sections[current][key] = value.strip()

    if not sections:
        raise LCFProfileError("LCF profile contains no sections.")
    return sections


def _numeric_array(values: dict[str, str], key: str, expected: int) -> list[float]:
    raw = values.get(key)
    if raw is None:
        raise LCFProfileError(f"LCF section is missing required key {key!r}.")
    try:
        parsed = [float(token) for token in raw.split()]
    except ValueError as exc:
        raise LCFProfileError(f"LCF key {key!r} contains a non-numeric value.") from exc
    if len(parsed) != expected:
        raise LCFProfileError(
            f"LCF key {key!r} has {len(parsed)} values; expected {expected}."
        )
    return parsed


def load_lcf_profile(path: str | Path) -> dict:
    """Load one profile from the designated 60W folder; never edits the source."""
    source = Path(path).resolve()
    root = LCF_ROOT.resolve()
    if not source.is_relative_to(root):
        raise LCFProfileError(
            f"Only profiles inside the designated 60W folder are allowed: {root}"
        )
    if not source.is_file() or source.suffix.lower() != ".lcf":
        raise LCFProfileError(
            f"LCF profile does not exist or is not an .lcf file: {source}"
        )

    raw_bytes = source.read_bytes()
    sections = _parse_sections(raw_bytes.decode("utf-8-sig"))
    if EXPECTED_SECTION not in sections:
        raise LCFProfileError(
            f"LCF profile is missing expected section [{EXPECTED_SECTION}]."
        )
    if len(sections) != 1:
        raise LCFProfileError(
            f"Expected exactly one LCF section [{EXPECTED_SECTION}], found: "
            + ", ".join(sections)
        )

    values = sections[EXPECTED_SECTION]
    count = len(CHANNELS)
    power_raw = _numeric_array(values, "Power", count)
    speed_raw = _numeric_array(values, "Speed", count)
    ppi = _numeric_array(values, "PPI", count)

    channels = []
    for channel, power, speed, density in zip(CHANNELS, power_raw, speed_raw, ppi):
        channels.append({
            **channel,
            "power_lcf": power,
            "power_percent": power / 10.0,
            "speed_lcf": speed,
            "speed_percent": speed / 10.0,
            "ppi": int(density) if density.is_integer() else density,
        })

    return {
        "machine_power_w": MACHINE_POWER_W,
        "profile_filename": source.name,
        "profile_relative_path": source.relative_to(REPOSITORY_ROOT).as_posix(),
        "profile_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "section": EXPECTED_SECTION,
        "channel_mapping_basis": "60W CB_2mm driver interface screenshot",
        "conversion_rule": "Power and Speed LCF values divided by 10; PPI unchanged",
        "channels": channels,
    }


def load_default_profile() -> dict:
    """Load the mandated 60W CB_2mm fallback profile."""
    return load_lcf_profile(LCF_ROOT / DEFAULT_PROFILE)
