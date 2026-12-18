#!/usr/bin/env python3
"""Test whether spline composition changes the segment-count effect.

Research-only nested comparison of Model C against Model D. Model D adds
spline-fraction x segment-count interactions, with condition-specific
interaction adjustments. It reuses the established controlled-test loader,
ridge fitting, and identical validation folds from
compare_controlled_time_v2_models.py.

No source data or production estimator is modified.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_SCRIPT = ROOT / "tools/compare_controlled_time_v2_models.py"
DEFAULT_OUTPUT = (
    ROOT / "data/cut_time_calibration/experimental_estimation/"
    "controlled_spline_segment_interaction_time_v2"
)
MODEL_C = "C_segment_plus_spline_condition"
MODEL_D = "D_spline_segment_condition_interaction"
MODELS = (MODEL_C, MODEL_D)


def load_base_module():
    spec = importlib.util.spec_from_file_location("controlled_model_comparison", BASE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load base analysis module: {BASE_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install_model_d(module):
    original_names = module.feature_names
    original_features = module.raw_features

    def feature_names(model):
        names = original_names(MODEL_C if model == MODEL_D else model)
        if model == MODEL_D:
            names += ["spline_x_segment_count"]
            names += [
                f"spline_x_segment_x_condition={machine}|{jct}"
                for machine, jct in module.CONDITIONS[1:]
            ]
        return names

    def raw_features(row, model):
        values = original_features(row, MODEL_C if model == MODEL_D else model)
        if model == MODEL_D:
            spline = row["spline_fraction"]
            segment_delta = (row["segment_count"] - 400.0) / 400.0
            interaction = spline * segment_delta
            values.append(interaction)
            values.extend(
                interaction if row["condition"] == condition else 0.0
                for condition in module.CONDITIONS[1:]
            )
        return values

    module.feature_names = feature_names
    module.raw_features = raw_features


def write_csv(path, rows):
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(input_path: Path, output_dir: Path):
    module = load_base_module()
    install_model_d(module)
    rows, errors = module.load_rows(input_path)
    primary = [row for row in rows if not row["flagged"]]
    if len(primary) < 30:
        raise ValueError(f"Only {len(primary)} usable primary vector observations")

    predictions = []
    summaries = []
    fold_manifest = []
    for dataset_name, dataset in (
        ("primary_flagged_excluded", primary),
        ("sensitivity_all_rows", rows),
    ):
        for validation in (
            "leave_one_geometry_configuration_out",
            "leave_one_spline_fraction_out",
        ):
            for model in MODELS:
                pred, fold_info = module.cross_validate(dataset, model, validation)
                predictions.extend(
                    [{**item, "dataset": dataset_name} for item in pred]
                )
                summaries.append({
                    "dataset": dataset_name,
                    "validation": validation,
                    "model": model,
                    **module.metrics(pred),
                })
                if model == MODEL_C:
                    fold_manifest.extend(
                        {"dataset": dataset_name, "validation": validation, **item}
                        for item in fold_info
                    )

    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "model_predictions.csv", predictions)
    write_csv(output_dir / "model_comparison_metrics.csv", summaries)
    write_csv(output_dir / "validation_folds.csv", fold_manifest)

    # Condition-level results make it possible to see whether any gain is
    # actually concentrated in the 60W / JcT OFF condition.
    condition_metrics = []
    for dataset_name in ("primary_flagged_excluded", "sensitivity_all_rows"):
        for validation in (
            "leave_one_geometry_configuration_out",
            "leave_one_spline_fraction_out",
        ):
            for model in MODELS:
                subset = [
                    item for item in predictions
                    if item["dataset"] == dataset_name
                    and item["validation"] == validation
                    and item["model"] == model
                ]
                conditions = sorted({
                    (item["machine"], item["jct"]) for item in subset
                })
                for machine, jct in conditions:
                    group = [
                        item for item in subset
                        if item["machine"] == machine and item["jct"] == jct
                    ]
                    condition_metrics.append({
                        "dataset": dataset_name,
                        "validation": validation,
                        "model": model,
                        "machine": machine,
                        "jct": jct,
                        **module.metrics(group),
                    })
    write_csv(output_dir / "condition_metrics.csv", condition_metrics)

    report = [
        "# Controlled time-v2: spline × segment interaction test",
        "",
        "Research-only nested comparison. Model C is the previous candidate.",
        "Model D adds spline-fraction × segment-count interaction terms, including",
        "condition-specific adjustments. Both models use ridge alpha 1.0 and",
        "identical held-out folds. No production estimator is modified.",
        "",
        f"- Input: `{input_path}`",
        f"- Source vector observations: {len(rows)}",
        f"- Primary observations: {len(primary)}",
        f"- Flagged sensitivity records: {', '.join(sorted(module.FLAGGED))}",
        "- Fixed path length: 20,000 mm; this does not test path-length scaling.",
        "- Filled-engraving rows are excluded.",
        "",
        "## Validation results",
        "",
        "| Dataset | Validation | Model | n | MAE (s) | RMSE (s) | Bias (s) |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for item in summaries:
        report.append(
            f"| {item['dataset']} | {item['validation']} | {item['model']} | "
            f"{item['n']} | {item['mae_s']:.2f} | {item['rmse_s']:.2f} | "
            f"{item['bias_s']:.2f} |"
        )
    report += [
        "",
        "## Condition-level results",
        "",
        "| Dataset | Validation | Model | Condition | n | MAE (s) | RMSE (s) | Bias (s) |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for item in condition_metrics:
        report.append(
            f"| {item['dataset']} | {item['validation']} | {item['model']} | "
            f"{item['machine']} {item['jct']} | {item['n']} | "
            f"{item['mae_s']:.2f} | {item['rmse_s']:.2f} | {item['bias_s']:.2f} |"
        )
    report += [
        "",
        "## Interpretation limits",
        "",
        "- Model D has additional flexibility. A lower training error is not the",
        "  criterion; judge it only by the held-out results shown above.",
        "- The design has one observation per controlled cell and is not a set",
        "  of independent production SVGs.",
        "- The 10% speed design is incomplete.",
        "- These results can indicate whether the interaction is worth further",
        "  testing; they do not establish its physical cause or production validity.",
        "- Do not transfer fitted parameters into the booking estimator.",
        "",
    ]
    (output_dir / "analysis_report.md").write_text(
        "\n".join(report), encoding="utf-8"
    )
    result = {
        "source_vector_observations": len(rows),
        "primary_observations": len(primary),
        "flagged_ids": sorted(module.FLAGGED),
        "parse_errors": errors,
        "models": list(MODELS),
        "alpha": module.ALPHA,
        "results": summaries,
        "condition_metrics": condition_metrics,
        "status": "research_only_no_production_changes",
    }
    (output_dir / "analysis_metrics.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=(
        ROOT / "data/cut_time_calibration/controlled_tests_master.csv"
    ))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run(args.input, args.output_dir)
    print("CONTROLLED TIME-V2 SPLINE × SEGMENT INTERACTION TEST")
    print(f"Source vector observations: {result['source_vector_observations']}")
    print(f"Primary observations: {result['primary_observations']}")
    for item in result["results"]:
        if item["dataset"] == "primary_flagged_excluded":
            print(
                f"  {item['validation']} / {item['model']}: "
                f"n={item['n']}, MAE={item['mae_s']:.1f}s, "
                f"RMSE={item['rmse_s']:.1f}s, bias={item['bias_s']:.1f}s"
            )
    print(f"Outputs: {args.output_dir}")
    print("Research only; production estimator unchanged.")


if __name__ == "__main__":
    main()
