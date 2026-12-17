import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "diagnose_runtime_features", ROOT / "tools" / "diagnose_runtime_features.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def make_row(index, machine="60W", condition="JcT ON"):
    return {
        "file": f"job_{index}.svg",
        "machine": machine,
        "jct_condition": condition,
        "actual_runtime_seconds": str(500 + index * 30),
        "cut_length_mm": str(8000 + index * 250),
        "vector_length_mm": str(4000 + index * 150),
        "total_segment_count": str(1000 + index * 50),
        "line_segment_count": str(900 + index * 45),
        "cubic_segment_count": str(100 + index * 5),
        "material_code": "CB",
        "material_thickness_mm": "2",
    }


class RuntimeFeatureDiagnosticTests(unittest.TestCase):
    def test_feature_variants_have_expected_dimensions(self):
        row = make_row(1)
        self.assertEqual(len(MODULE._features(row, "baseline")), 5)
        self.assertEqual(len(MODULE._features(row, "split_line_cubic")), 6)
        self.assertEqual(len(MODULE._features(row, "cubic_fraction")), 6)
        self.assertEqual(len(MODULE._features(row, "material_thickness")), 7)

    def test_leave_one_job_out_scores_all_rows(self):
        rows = [make_row(i, machine="100W" if i % 2 else "60W",
                         condition="JcT OFF" if i % 3 == 0 else "JcT ON")
                for i in range(10)]
        metrics, predictions = MODULE._score(rows, "baseline", "leave_one_job_out")
        self.assertEqual(metrics["n"], 10)
        self.assertEqual(len(predictions), 10)

    def test_condition_holdout_keeps_groups_separate(self):
        rows = [
            make_row(i, machine="60W", condition="JcT ON") for i in range(8)
        ] + [
            make_row(i + 8, machine="100W", condition="JcT ON") for i in range(8)
        ]
        metrics, predictions = MODULE._score(
            rows, "baseline", "leave_one_condition_out"
        )
        self.assertEqual(metrics["n"], 16)
        self.assertEqual(
            {p["machine"] for p in predictions}, {"60W", "100W"}
        )


if __name__ == "__main__":
    unittest.main()
