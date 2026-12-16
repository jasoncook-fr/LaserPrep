from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "import_machine_cycle_workbook.py"
SPEC = importlib.util.spec_from_file_location("machine_cycle_import", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (421, 421.0),
        ("=60*7+1", 421.0),
        ("=15*60+7", 907.0),
        ("=20000/(15*60+7)", 20000 / 907),
    ],
)
def test_number_reads_numeric_values_and_arithmetic_formulas(value, expected):
    assert MODULE.number(value) == pytest.approx(expected)


@pytest.mark.parametrize("value", [None, "", "normal", "=SUM(A1:A3)", "=A1+2"])
def test_number_preserves_missing_and_rejects_non_arithmetic_formulas(value):
    if isinstance(value, str) and value.startswith("="):
        with pytest.raises(ValueError):
            MODULE.number(value)
    else:
        assert MODULE.number(value) is None


def test_documented_n4_correction_is_explicit():
    correction = MODULE.CORRECTED_DURATION_CELLS[("same distance", "N4")]
    assert correction["source_value"] == 907.0
    assert correction["corrected_value"] == 1625.0
