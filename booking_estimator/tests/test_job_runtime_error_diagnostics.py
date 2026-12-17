import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.diagnose_job_runtime_errors import analyse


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
        "material_code": "CB" if index % 2 else "PLY",
        "material_thickness_mm": "2" if index % 2 else "3",
    }


class JobRuntimeErrorDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            make_row(i, "60W", "JcT ON") for i in range(8)
        ] + [
            make_row(i + 8, "100W", "JcT ON") for i in range(8)
        ]

    def test_creates_paired_job_comparisons_for_both_validations(self):
        result = analyse(self.rows)
        loo = [r for r in result["job_comparisons"]
               if r["validation"] == "leave_one_job_out"]
        condition = [r for r in result["job_comparisons"]
                     if r["validation"] == "leave_one_condition_out"]
        self.assertEqual(len(loo), 16)
        self.assertEqual(len(condition), 16)
        self.assertTrue(all("baseline_error_s" in r and "additive_error_s" in r
                            for r in loo))

    def test_includes_geometry_and_metadata_diagnostics(self):
        result = analyse(self.rows)
        first = result["job_features"][0]
        self.assertIn("vector_to_cut_length_ratio", first)
        self.assertIn("segments_per_total_km", first)
        self.assertIn("cubic_segment_fraction", first)
        self.assertIn("material_thickness_group", first)
        summary = result["summaries"]["existing_baseline__leave_one_job_out"]
        self.assertIn("by_condition", summary)
        self.assertIn("error_feature_spearman", summary)

    def test_prediction_errors_are_cross_validated(self):
        result = analyse(self.rows)
        self.assertEqual(len(result["prediction_rows"]), 64)
        self.assertTrue(all("absolute_error_s" in r for r in result["prediction_rows"]))

    def test_flags_jobs_that_both_models_miss(self):
        result = analyse(self.rows)
        self.assertEqual(
            len([r for r in result["difficult_jobs"]
                 if r["validation"] == "leave_one_job_out"]), 16
        )


if __name__ == "__main__":
    unittest.main()
