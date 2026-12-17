import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.diagnose_svg_structure_runtime import analyse, _discover_features


def make_row(index, machine="60W", condition="JcT ON"):
    return {
        "file": f"job_{index}.svg",
        "machine": machine,
        "jct_condition": condition,
        "actual_runtime_seconds": str(500 + index * 30),
        "cut_length_mm": str(6000 + index * 250),
        "vector_length_mm": str(2000 + index * 150),
        "total_segment_count": str(400 + index * 10),
        "line_segment_count": str(300 + index * 5),
        "cubic_segment_count": str(100 + index * 5),
        "svg_element_count": str(50 + index * 3),
        "svg_path_count": str(10 + index),
        "blue_path_count": str(5 + index),
        "green_path_count": str(3 + index),
        "blue_length_mm": str(4000 + index * 100),
        "green_length_mm": str(2000 + index * 80),
        "material_code": "CB" if index % 2 else "PLY",
        "material_thickness_mm": "2" if index % 2 else "3",
        "analysis_status": "ok",
        "coverage_status": "complete",
        "fill_area_mm2": "0",
        "fill_area_unmeasured_element_count": "0",
        "unmapped_length_mm": "0",
    }


class SvgStructureRuntimeDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            make_row(i, "60W", "JcT ON") for i in range(8)
        ] + [
            make_row(i + 8, "100W", "JcT ON") for i in range(8)
        ]

    def test_discovers_numeric_structure_and_operation_columns(self):
        fields = _discover_features(self.rows)
        self.assertIn("svg_path_count", fields)
        self.assertIn("blue_path_count", fields)
        self.assertIn("green_length_mm", fields)
        self.assertNotIn("actual_runtime_seconds", fields)
        self.assertNotIn("material_thickness_mm", fields)

    def test_creates_paired_cross_validated_predictions(self):
        result = analyse(self.rows)
        loo = [r for r in result["job_comparisons"]
               if r["validation"] == "leave_one_job_out"]
        condition = [r for r in result["job_comparisons"]
                     if r["validation"] == "leave_one_condition_out"]
        self.assertEqual(len(loo), 16)
        self.assertEqual(len(condition), 16)
        self.assertTrue(all("baseline_error_s" in r and "additive_error_s" in r
                            for r in loo))

    def test_includes_discovered_features_in_correlations_and_job_table(self):
        result = analyse(self.rows)
        names = {r["feature"] for r in
                 result["summaries"]["existing_baseline__leave_one_job_out"]
                 ["feature_correlations"]}
        self.assertIn("svg_path_count", names)
        self.assertIn("blue_length_mm", names)
        self.assertIn("green_path_count", names)
        self.assertIn("svg_path_count", result["job_geometry"][0])

    def test_does_not_change_models_or_filter_out_eligible_jobs(self):
        result = analyse(self.rows)
        self.assertEqual(result["eligible_jobs"], 16)
        self.assertEqual(len(result["prediction_rows"]), 64)


if __name__ == "__main__":
    unittest.main()
