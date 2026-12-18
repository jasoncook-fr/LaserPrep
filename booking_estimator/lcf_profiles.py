"""Read-only loader for the active 60W laser-driver LCF profiles."""
from __future__ import annotations

import hashlib
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
LCF_ROOT = REPOSITORY_ROOT / "data" / "cut_time_calibration" / "lcf_files" / "60W"
DEFAULT_PROFILE = "Carton bois 2mm.lcf"
MACHINE_POWER_W = 60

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


def _parse_values(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.lstrip("\ufeff").splitlines():
        line = raw_line.strip()
        if not line or line.startswith((";", "#", "[")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _numeric_array(values: dict[str, str], key: str, expected: int) -> list[float]:
    raw = values.get(key)
    if raw is None:
        raise LCFProfileError(f"LCF profile is missing required key {key!r}.")
    try:
        parsed = [float(token) for token in raw.split()]
    except ValueError as exc:
        raise LCFProfileError(f"LCF key {key!r} contains a non-numeric value.") from exc
    if len(parsed) != expected:
        raise LCFProfileError(f"LCF key {key!r} has {len(parsed)} values; expected {expected}.")
    return parsed


def load_lcf_profile(path: str | Path) -> dict:
    """Load one profile from the designated 60W folder; never edits the source."""
    source = Path(path).resolve()
    root = LCF_ROOT.resolve()
    if not source.is_relative_to(root):
        raise LCFProfileError(f"Only profiles inside the designated 60W folder are allowed: {root}")
    if not source.is_file() or source.suffix.lower() != ".lcf":
        raise LCFProfileError(f"LCF profile does not exist or is not an .lcf file: {source}")

    raw_bytes = source.read_bytes()
    values = _parse_values(raw_bytes.decode("utf-8-sig"))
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
        "channel_mapping_basis": "60W CB_2mm driver interface screenshot",
        "conversion_rule": "Power and Speed LCF values divided by 10; PPI unchanged",
        "channels": channels,
    }


def load_default_profile() -> dict:
    """Load the mandated 60W CB_2mm fallback profile."""
    return load_lcf_profile(LCF_ROOT / DEFAULT_PROFILE)
