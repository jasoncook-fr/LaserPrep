#!/usr/bin/env python3
"""Fit and evaluate the experimental job-level runtime candidate."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from booking_estimator.empirical_runtime_candidate import fit_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_summary_csv", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/machine_cycle_calibration/empirical_candidate/model.json"))
    parser.add_argument("--alpha", type=float, default=1.0)
    args = parser.parse_args()
    model, predictions = fit_csv(args.batch_summary_csv, args.output, args.alpha)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # fit_csv writes only after the parent directory exists; write again if it was newly created.
    args.output.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    print("EXPERIMENTAL EMPIRICAL RUNTIME CANDIDATE")
    print(f"Eligible complete vector-only jobs: {model['training_observations']}")
    print("Validation: leave-one-job-out")
    for key, value in model["validation"].items():
        if key != "method":
            print(f"{key}: {value:.2f}" if isinstance(value, float) else f"{key}: {value}")
    print(f"Model: {args.output}")
    print("Production estimator unchanged.")


if __name__ == "__main__":
    main()
