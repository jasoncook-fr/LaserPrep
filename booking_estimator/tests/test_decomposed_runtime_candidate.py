import unittest
from pathlib import Path
import sys

# Make the repository root importable when pytest is launched via its console script.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.decomposed_runtime_candidate import (
    CONDITIONS, REFERENCE_CONDITION, feature_vector, fit_model, predict,
    cross_validate,
)


def make_row(index, machine="60W", condition="JcT ON"):
    return {
        "file": f"job_{index}.svg",
        "machine": machine,
        "jct_condition": condition,
        "actual_runtime_seconds": str(400 + index * 35),
        "cut_length_mm": str(7000 + index * 300),
        "vector_length_mm": str(3000 + index * 250),
    }


class DecomposedRuntimeCandidateTests(unittest.TestCase):
    def test_reference_condition_is_encoded_as_zero_adjustment(self):
        row = make_row(1)
        self.assertEqual(feature_vector(row), [0.0073, 0.00325, 0.0, 0.0, 0.0])
        self.assertEqual(REFERENCE_CONDITION, ("60W", "JcT ON"))

    def test_non_reference_condition_uses_one_indicator(self):
        row = make_row(1, machine="100W", condition="JcT OFF")
        features = feature_vector(row)
        self.assertEqual(features[0], 0.0073)
        self.assertEqual(features[1], 0.00325)
        self.assertEqual(features[2:], [0.0, 0.0, 1.0])
        self.assertEqual(len(CONDITIONS), 4)

    def test_fit_and_predict_produce_nonnegative_runtime(self):
        rows = [
            make_row(i, machine="100W" if i % 2 else "60W",
                     condition="JcT OFF" if i % 3 == 0 else "JcT ON")
            for i in range(12)
        ]
        model = fit_model(rows)
        self.assertEqual(model["training_observations"], 12)
        self.assertTrue(model["not_for_production"])
        self.assertEqual(model["model_version"], 2)
        self.assertGreaterEqual(predict(model, rows[0]), 0)

    def test_leave_one_job_out_scores_each_job(self):
        rows = [
            make_row(i, machine="100W" if i % 2 else "60W",
                     condition="JcT OFF" if i % 3 == 0 else "JcT ON")
            for i in range(12)
        ]
        metrics, predictions = cross_validate(rows)
        self.assertEqual(metrics["n"], 12)
        self.assertEqual(len(predictions), 12)

    def test_condition_holdout_uses_only_supported_folds(self):
        rows = [
            make_row(i, machine="60W", condition="JcT ON") for i in range(8)
        ] + [
            make_row(i + 8, machine="100W", condition="JcT ON") for i in range(8)
        ]
        metrics, predictions = cross_validate(
            rows, method="leave_one_condition_out"
        )
        self.assertEqual(metrics["n"], 16)
        self.assertEqual(
            {item["machine"] for item in predictions}, {"60W", "100W"}
        )

    def test_unknown_condition_is_rejected(self):
        with self.assertRaises(ValueError):
            feature_vector(make_row(1, machine="80W"))


if __name__ == "__main__":
    unittest.main()
