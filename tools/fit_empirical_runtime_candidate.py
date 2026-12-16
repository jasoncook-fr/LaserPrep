#!/usr/bin/env python3
"""Fit and evaluate the experimental job-level runtime candidate."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow direct execution from the repository root without requiring an
# installed package or an externally configured PYTHONPATH.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.empirical_runtime_candidate import fit_csv


def duration(seconds):
    seconds = round(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/machine_cycle_calibration/empirical_candidate/model.json"),
    )
    parser.add_argument("--alpha", type=float, default=1.0)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    model, predictions = fit_csv(args.batch_summary_csv, args.output, args.alpha)
    print("EXPERIMENTAL EMPIRICAL RUNTIME CANDIDATE")
    print(f"Eligible complete vector-only jobs: {model['training_observations']}")
    print("Validation: leave-one-job-out")
    for key, value in model["validation"].items():
        if key != "method":
            print(f"{key}: {value:.2f}" if isinstance(value, float) else f"{key}: {value}")

    print("\nPer-job leave-one-out predictions (error = predicted - actual):")
    print(f"{'Actual':>8} {'Predicted':>10} {'Error':>10} {'File'}")
    for item in sorted(predictions, key=lambda row: row["actual_s"]):
        error = item["error_s"]
        print(
            f"{duration(item['actual_s']):>8} "
            f"{duration(item['predicted_s']):>10} "
            f"{error / 60:+9.1f}m "
            f"{item['file']}"
        )
    print(f"\nModel: {args.output}")
    print("Production estimator unchanged.")


if __name__ == "__main__":
    main()
