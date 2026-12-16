import unittest
from pathlib import Path
import sys

# Make the repository root importable when pytest is launched via its console script.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.empirical_runtime_candidate import (
    eligible_rows, feature_vector, fit_model, leave_one_out, metrics, predict,
)


def make_row(file="job.svg", machine="60W", jct="JcT ON", cut=10000, vector=5000, segments=1000, actual=600):
    return {
        "file": file, "analysis_status": "ok", "coverage_status": "complete",
        "actual_runtime_seconds": str(actual), "machine": machine, "jct_condition": jct,
        "cut_length_mm": str(cut), "vector_length_mm": str(vector),
        "total_segment_count": str(segments), "fill_area_mm2": "0",
        "fill_area_unmeasured_element_count": "0", "unmapped_length_mm": "0",
    }


class EmpiricalRuntimeCandidateTests(unittest.TestCase):
    def test_filters_incomplete_and_filled_jobs(self):
        rows = [make_row(), make_row("fill.svg")]
        rows[1]["fill_area_mm2"] = "20"
        self.assertEqual(len(eligible_rows(rows)), 1)

    def test_allows_only_small_unmapped_remainder(self):
        rows = [make_row("small.svg"), make_row("large.svg")]
        rows[0]["unmapped_length_mm"] = "50"
        rows[1]["unmapped_length_mm"] = "50.1"
        self.assertEqual([r["file"] for r in eligible_rows(rows)], ["small.svg"])

    def test_fit_and_predict(self):
        rows = [make_row(str(i), actual=400 + i * 30, cut=5000 + i * 500, vector=3000 + i * 200,
                         segments=800 + i * 100, machine="100W" if i % 2 else "60W",
                         jct="JcT OFF" if i % 3 == 0 else "JcT ON") for i in range(10)]
        model = fit_model(rows)
        self.assertGreater(predict(model, rows[0]), 0)

    def test_leave_one_out_metrics(self):
        rows = [make_row(str(i), actual=400 + i * 30, cut=5000 + i * 500, vector=3000 + i * 200,
                         segments=800 + i * 100) for i in range(10)]
        result = metrics(leave_one_out(rows))
        self.assertEqual(result["n"], 10)
        self.assertGreaterEqual(result["mae_s"], 0)


if __name__ == "__main__":
    unittest.main()
