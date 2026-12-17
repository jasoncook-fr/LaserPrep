import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "analyze_real_job_geometry_rates",
    ROOT / "tools" / "analyze_real_job_geometry_rates.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def make_row(file, machine, condition, actual, cut, vector, segments):
    return {
        "file": file,
        "machine": machine,
        "jct_condition": condition,
        "actual_runtime_seconds": str(actual),
        "cut_length_mm": str(cut),
        "vector_length_mm": str(vector),
        "total_segment_count": str(segments),
    }


class RealJobGeometryRateTests(unittest.TestCase):
    def test_reports_whole_cycle_ratios_not_speed_claims(self):
        rows = [
            make_row("a.svg", "60W", "JcT ON", 600, 10000, 5000, 1000),
            make_row("b.svg", "60W", "JcT ON", 900, 15000, 5000, 1500),
            make_row("c.svg", "100W", "JcT ON", 800, 10000, 10000, 2000),
        ]
        result = MODULE.analyse(rows)
        self.assertEqual(result["raw_eligible_jobs"], 3)
        first = result["jobs"][0]
        self.assertAlmostEqual(first["complete_cycle_seconds_per_cut_km"], 60.0)
        self.assertAlmostEqual(first["complete_cycle_seconds_per_total_km"], 40.0)
        self.assertIn("not laser-on time", result["interpretation_limits"][0])

    def test_condition_groups_and_repeated_geometry(self):
        rows = [
            make_row("on.svg", "60W", "JcT ON", 300, 10000, 5000, 1000),
            make_row("off.svg", "60W", "JcT OFF", 900, 10000, 5000, 1000),
            make_row("other.svg", "100W", "JcT ON", 700, 12000, 3000, 800),
        ]
        result = MODULE.analyse(rows)
        self.assertEqual(result["condition_counts"]["60W JcT ON"], 1)
        self.assertEqual(result["condition_counts"]["60W JcT OFF"], 1)
        self.assertEqual(len(result["repeated_geometry_across_conditions"]), 1)

    def test_spearman_handles_ties(self):
        self.assertAlmostEqual(MODULE._spearman([1, 1, 2], [2, 2, 3]), 1.0)


if __name__ == "__main__":
    unittest.main()
