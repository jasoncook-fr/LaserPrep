#!/usr/bin/env python3
"""Evaluate runtime-v2 research models directly from central LaserPrep ledgers.

Research only. Reads production_jobs_master.csv and
production_job_geometry_features.csv; it does not modify source observations or
the production booking estimator. Validation keeps identical geometry groups
together. Run from any directory:

  python tools/evaluate_runtime_v2.py
  python tools/evaluate_runtime_v2.py --geometry-version laserprep-svg-path-v2.2-relative-mm.1
  python tools/evaluate_runtime_v2.py --holdout-job-id JOB-0029
  python tools/evaluate_runtime_v2.py --holdout-job-ids JOB-0019,JOB-0020,JOB-0021,JOB-0022,JOB-0023,JOB-0024,JOB-0025,JOB-0026,JOB-0027,JOB-0028,JOB-0029
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booking_estimator.runtime_v2_candidate import ALPHA, fit_model, predict_raw

DATA = ROOT / "data" / "cut_time_calibration"
PRODUCTION_DEFAULT = DATA / "production_jobs_master.csv"
GEOMETRY_DEFAULT = DATA / "production_job_geometry_features.csv"
OUTPUT_DEFAULT = DATA / "experimental_estimation" / "runtime_v2_central"
BASE_MODELS = ("distance", "geometry")


def read_csv(path: Path):
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def numeric(row, key):
    raw = row.get(key)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid numeric field {key!r}: {raw!r}")
    if not math.isfinite(value):
        raise ValueError(f"Non-finite {key}: {value}")
    return value


def optional_numeric(row, key):
    raw = row.get(key)
    if raw is None or str(raw).strip() == "":
        return None
    return numeric(row, key)


def percentile(values, fraction):
    """Linearly interpolated percentile; fraction is between 0 and 1."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def metrics(predictions):
    """Score only physically admissible predictions; report invalid outputs separately."""
    invalid = [
        row for row in predictions
        if row.get("prediction_status") != "ok"
    ]
    valid = [
        row for row in predictions
        if row.get("prediction_status") == "ok"
    ]
    base = {
        "n": len(valid),
        "total_predictions": len(predictions),
        "negative_prediction_n": len(invalid),
        "negative_prediction_job_ids": [row["job_id"] for row in invalid],
        "mae_s": None, "rmse_s": None, "bias_s": None,
        "mape_pct": None, "median_absolute_percentage_error_pct": None,
        "p90_absolute_percentage_error_pct": None,
        "max_absolute_percentage_error_pct": None,
        "within_10_percent_n": 0, "within_10_percent_pct": None,
    }
    if not valid:
        return base

    errors = [float(row["predicted_s"]) - float(row["actual_s"])
              for row in valid]
    absolute_percentage_errors = [
        abs(error) / float(row["actual_s"]) * 100.0
        for error, row in zip(errors, valid)
    ]
    within_10 = sum(value <= 10.0 for value in absolute_percentage_errors)
    base.update({
        "mae_s": sum(abs(error) for error in errors) / len(errors),
        "rmse_s": math.sqrt(sum(error * error for error in errors) / len(errors)),
        "bias_s": sum(errors) / len(errors),
        "mape_pct": sum(absolute_percentage_errors) / len(absolute_percentage_errors),
        "median_absolute_percentage_error_pct": percentile(absolute_percentage_errors, 0.50),
        "p90_absolute_percentage_error_pct": percentile(absolute_percentage_errors, 0.90),
        "max_absolute_percentage_error_pct": max(absolute_percentage_errors),
        "within_10_percent_n": within_10,
        "within_10_percent_pct": within_10 / len(absolute_percentage_errors) * 100.0,
    })
    return base


def prediction_fields(model, row):
    """Keep the raw regression output and flag non-physical negative values."""
    raw_prediction = predict_raw(model, row)
    negative = raw_prediction < 0.0
    return {
        "raw_predicted_s": raw_prediction,
        "predicted_s": max(0.0, raw_prediction),
        "prediction_status": "negative_prediction_clipped" if negative else "ok",
    }


def select_geometry_version(geometry_rows, requested=None):
    versions = sorted({row["geometry_extraction_version"] for row in geometry_rows
                       if row.get("geometry_extraction_version")})
    if requested:
        if requested not in versions:
            raise ValueError(
                f"Geometry version {requested!r} not found. Available: {versions}"
            )
        return requested
    if not versions:
        raise ValueError("Geometry ledger contains no extraction versions.")
    counts = Counter(row["geometry_extraction_version"] for row in geometry_rows)
    latest = {
        version: max(
            row.get("extracted_at_utc", "")
            for row in geometry_rows
            if row.get("geometry_extraction_version") == version
        )
        for version in versions
    }
    # Prefer greatest job coverage; on a tie, prefer the most recently extracted
    # version. This keeps a partial new extraction from displacing a full cohort.
    return max(versions, key=lambda version: (counts[version], latest[version], version))


def load_central_dataset(production_path, geometry_path, geometry_version=None):
    production_rows = read_csv(production_path)
    geometry_rows = read_csv(geometry_path)
    selected_version = select_geometry_version(geometry_rows, geometry_version)
    geometry_rows = [row for row in geometry_rows
                     if row["geometry_extraction_version"] == selected_version]

    production_by_id = {row["job_id"]: row for row in production_rows}
    geometry_by_id = {}
    for row in geometry_rows:
        job_id = row["job_id"]
        if job_id in geometry_by_id:
            raise ValueError(
                f"Duplicate geometry rows for {job_id} in version {selected_version}"
            )
        geometry_by_id[job_id] = row

    merged = []
    skipped = []
    for job in production_rows:
        job_id = (job.get("job_id") or "").strip()
        if job_id and job_id not in geometry_by_id and optional_numeric(
            job, "actual_time_seconds"
        ) is not None:
            skipped.append(
                f"{job_id}: no geometry row for extraction version {selected_version}"
            )
    for job_id, geometry in geometry_by_id.items():
        job = production_by_id.get(job_id)
        if job is None:
            skipped.append(f"{job_id}: no matching production observation")
            continue
        master_hash = (job.get("source_svg_sha256") or "").strip().lower()
        geometry_hash = (geometry.get("source_svg_sha256") or "").strip().lower()
        if not master_hash or master_hash != geometry_hash:
            skipped.append(f"{job_id}: source SVG checksum missing or mismatched")
            continue
        if geometry.get("geometry_quality_status") != "ok":
            skipped.append(
                f"{job_id}: geometry quality is {geometry.get('geometry_quality_status')!r}"
            )
            continue
        actual = optional_numeric(job, "actual_time_seconds")
        if actual is None or actual <= 0:
            skipped.append(f"{job_id}: no valid measured runtime")
            continue
        machine = (job.get("machine") or "").strip()
        if machine not in ("60W", "100W"):
            skipped.append(f"{job_id}: machine missing or unsupported")
            continue

        cut = numeric(geometry, "blue_cut_straight_mm") + numeric(
            geometry, "blue_cut_curve_mm"
        )
        vector = (
            numeric(geometry, "green_vector_mm")
            + numeric(geometry, "red_vector_mm")
            + numeric(geometry, "black_stroke_length_mm")
        )
        jct = (job.get("jct_curves") or "").strip().upper()
        optim = (job.get("optim_vectors") or "").strip().upper()
        material_family = (job.get("material_family") or "").strip()
        material_thickness = (job.get("material_thickness_mm") or "").strip()
        # Older production rows store an explicit combined material label,
        # e.g. "Carton gris 2mm", rather than normalized family/thickness
        # columns. Recognize only these exact documented catalogue forms;
        # never infer from filenames or free-text notes.
        legacy_material = (job.get("material") or "").strip()
        legacy_material_map = {
            "Carton gris 2mm": ("Carton gris", "2"),
            "Carton bois 1mm": ("Carton bois", "1"),
            "Carton bois 2mm": ("Carton bois", "2"),
            "Carton bois 3mm": ("Carton bois", "3"),
            "CB-1.5": ("Carton bois", "1.5"),
            "CB-1.5mm": ("Carton bois", "1.5"),
            "CB-2mm": ("Carton bois", "2"),
            "CB-3mm": ("Carton bois", "3"),
        }
        if legacy_material in legacy_material_map:
            legacy_family, legacy_thickness = legacy_material_map[legacy_material]
            material_family = material_family or legacy_family
            material_thickness = material_thickness or legacy_thickness
        loaded_profile = (job.get("profile_filename") or "").strip()
        missing_conditions = []
        if not machine:
            missing_conditions.append("machine")
        if not material_family:
            missing_conditions.append("material_family")
        if not material_thickness:
            missing_conditions.append("material_thickness_mm")
        if not loaded_profile:
            missing_conditions.append("actual_loaded_lcf_profile")
        if jct not in ("ON", "OFF"):
            missing_conditions.append("jct_curves")
        if optim not in ("ON", "OFF"):
            missing_conditions.append("optim_vectors")
        row = {
            "job_id": job_id,
            "file": job.get("svg_filename") or job_id,
            "machine": machine,
            "actual_runtime_seconds": actual,
            "cut_length_mm": cut,
            "vector_length_mm": vector,
            "total_segment_count": numeric(geometry, "total_segment_count"),
            "total_point_count": numeric(geometry, "total_point_count"),
            "geometry_group": "",
            "geometry_fingerprint": geometry.get("geometry_fingerprint", ""),
            "_observation_group_id": (job.get("observation_group_id") or "").strip(),
            "jct_condition_resolved": jct if jct in ("ON", "OFF") else "",
            "optim_vectors_resolved": optim if optim in ("ON", "OFF") else "",
            "runtime_source": job.get("runtime_source", ""),
            "measurement_method": job.get("measurement_method", ""),
            "material_family": material_family,
            "material_thickness_mm": material_thickness,
            "profile_filename": loaded_profile,
            "profile_candidate_filename": job.get("profile_candidate_filename", ""),
            "condition_completeness": "complete" if not missing_conditions else "incomplete",
            "missing_condition_fields": ";".join(missing_conditions),
            "source_svg_sha256": master_hash,
            "geometry_extraction_version": selected_version,
        }
        merged.append(row)

    # Build connected geometry groups from both sources of evidence. A
    # fingerprint can join byte-different but path-identical SVGs; an explicit
    # observation_group_id can join known equivalent variants with different
    # path serialization. Using only one would split repeated geometry.
    parent = list(range(len(merged)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left, right):
        a, b = find(left), find(right)
        if a != b:
            parent[b] = a

    seen_group_keys = {}
    for index, row in enumerate(merged):
        fingerprint = row["geometry_fingerprint"] or row["source_svg_sha256"]
        explicit_group = row["_observation_group_id"]
        for key in (
            f"fingerprint:{fingerprint}" if fingerprint else "",
            f"observation:{explicit_group}" if explicit_group else "",
        ):
            if not key:
                continue
            if key in seen_group_keys:
                union(index, seen_group_keys[key])
            else:
                seen_group_keys[key] = index

    components = defaultdict(list)
    for index, row in enumerate(merged):
        components[find(index)].append(row["job_id"])
    for index, row in enumerate(merged):
        component_ids = components[find(index)]
        row["geometry_group"] = "geometry-group:" + min(component_ids)
        row.pop("_observation_group_id", None)

    merged.sort(key=lambda row: row["job_id"])
    if not merged:
        raise ValueError(
            "No production observations could be joined to valid geometry rows. "
            "Check job IDs, SHA-256 values and geometry quality status."
        )
    return merged, selected_version, skipped


def condition_eligible(rows):
    selected = [
        row for row in rows
        if row["jct_condition_resolved"] in ("ON", "OFF")
    ]
    by_condition = defaultdict(set)
    for row in selected:
        by_condition[(row["machine"], row["jct_condition_resolved"])].add(
            row["geometry_group"]
        )
    # Avoid fitting a condition effect from one run or one repeated geometry.
    usable = (
        len(selected) >= 7
        and len(by_condition) >= 2
        and all(len(groups) >= 2 for groups in by_condition.values())
    )
    return selected, by_condition, usable


def grouped_cross_validation(rows, model_name):
    groups = defaultdict(list)
    for row in rows:
        groups[row["geometry_group"]].append(row)
    if len(groups) < 3:
        raise ValueError(
            f"{model_name}: at least 3 distinct geometry groups are required; "
            f"found {len(groups)}"
        )

    predictions = []
    for held_group in sorted(groups):
        held_rows = groups[held_group]
        training_rows = [row for row in rows if row["geometry_group"] != held_group]
        minimum = max(4, len({
            "distance": ("cut_length_km", "vector_length_km"),
            "geometry": ("cut_length_km", "vector_length_km", "segments_k"),
            "condition": ("cut_length_km", "vector_length_km", "segments_k",
                          "condition_60W_JcT_OFF", "condition_100W_JcT_ON"),
        }[model_name]) + 1)
        if len(training_rows) < minimum:
            raise ValueError(
                f"{model_name}: holding out {held_group} leaves "
                f"{len(training_rows)} training rows; {minimum} required"
            )
        model = fit_model(training_rows, model_name, alpha=ALPHA)
        for row in held_rows:
            actual = row["actual_runtime_seconds"]
            prediction = prediction_fields(model, row)
            predictions.append({
                "job_id": row["job_id"],
                "file": row["file"],
                "geometry_group": held_group,
                "model": model_name,
                "actual_s": actual,
                **prediction,
                "error_s": prediction["predicted_s"] - actual,
                "absolute_percentage_error_pct": abs(prediction["predicted_s"] - actual) / actual * 100.0,
                "condition_completeness": row["condition_completeness"],
                "missing_condition_fields": row["missing_condition_fields"],
            })
    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production-ledger", type=Path, default=PRODUCTION_DEFAULT)
    parser.add_argument("--geometry-ledger", type=Path, default=GEOMETRY_DEFAULT)
    parser.add_argument("--geometry-version")
    parser.add_argument("--holdout-job-id",
                        help="Hold out the entire geometry group containing one job.")
    parser.add_argument("--holdout-job-ids",
                        help="Comma-separated job IDs; hold out every selected job's entire geometry group.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DEFAULT)
    args = parser.parse_args()

    rows, version, skipped = load_central_dataset(
        args.production_ledger, args.geometry_ledger, args.geometry_version
    )
    holdout_rows = []
    requested_holdout_ids = set()
    if args.holdout_job_id and args.holdout_job_ids:
        raise ValueError("Use only one of --holdout-job-id or --holdout-job-ids.")
    if args.holdout_job_id:
        requested_holdout_ids.add(args.holdout_job_id.strip())
    elif args.holdout_job_ids:
        requested_holdout_ids.update(
            item.strip() for item in args.holdout_job_ids.split(",") if item.strip()
        )
    if requested_holdout_ids:
        available_ids = {row["job_id"] for row in rows}
        missing_ids = sorted(requested_holdout_ids - available_ids)
        if missing_ids:
            raise ValueError(f"Holdout job IDs not found in eligible joined data: {missing_ids}")
        held_groups = {
            row["geometry_group"] for row in rows
            if row["job_id"] in requested_holdout_ids
        }
        holdout_rows = [row for row in rows if row["geometry_group"] in held_groups]
        rows = [row for row in rows if row["geometry_group"] not in held_groups]
        if len(rows) < 4:
            raise ValueError("Holdout leaves fewer than four training observations.")

    if len(rows) < 5:
        raise ValueError(f"Only {len(rows)} training observations; at least 5 required.")

    groups = defaultdict(list)
    for row in rows:
        groups[row["geometry_group"]].append(row)

    model_rows = {name: rows for name in BASE_MODELS}
    condition_rows, condition_groups, condition_ok = condition_eligible(rows)
    if condition_ok:
        model_rows["condition"] = condition_rows

    cv_predictions = []
    summaries = []
    fitted_models = {}
    for model_name, cohort in model_rows.items():
        cv = grouped_cross_validation(cohort, model_name)
        cv_predictions.extend(cv)
        summaries.append({
            "model": model_name,
            "validation": "leave_one_geometry_group_out",
            **metrics(cv),
        })
        fitted_models[model_name] = fit_model(cohort, model_name, alpha=ALPHA)

    holdout_predictions = []
    holdout_model_exclusions = []
    for model_name, cohort in model_rows.items():
        model = fit_model(cohort, model_name, alpha=ALPHA)
        for row in holdout_rows:
            if model_name == "condition" and row["jct_condition_resolved"] not in ("ON", "OFF"):
                holdout_model_exclusions.append({
                    "job_id": row["job_id"],
                    "model": model_name,
                    "reason": "JcT condition is not independently confirmed; condition model cannot predict this row.",
                })
                continue
            prediction = prediction_fields(model, row)
            holdout_predictions.append({
                "job_id": row["job_id"],
                "file": row["file"],
                "geometry_group": row["geometry_group"],
                "model": model_name,
                "actual_s": row["actual_runtime_seconds"],
                **prediction,
                "error_s": prediction["predicted_s"] - row["actual_runtime_seconds"],
                "absolute_percentage_error_pct": (
                    abs(prediction["predicted_s"] - row["actual_runtime_seconds"])
                    / row["actual_runtime_seconds"] * 100.0
                ),
                "runtime_source": row["runtime_source"],
                "measurement_method": row["measurement_method"],
                "jct_condition_resolved": row["jct_condition_resolved"],
                "condition_completeness": row["condition_completeness"],
                "missing_condition_fields": row["missing_condition_fields"],
            })

    holdout_summaries = []
    for model_name in model_rows:
        model_predictions = [
            item for item in holdout_predictions if item["model"] == model_name
        ]
        holdout_summaries.append({
            "model": model_name,
            "validation": "chronological_or_user_selected_geometry_group_holdout",
            **metrics(model_predictions),
        })

    def cohort_summaries(prediction_rows, validation_name):
        output = []
        cohorts = sorted({item["condition_completeness"] for item in prediction_rows})
        for model_name in model_rows:
            for cohort_name in cohorts:
                subset = [
                    item for item in prediction_rows
                    if item["model"] == model_name
                    and item["condition_completeness"] == cohort_name
                ]
                if subset:
                    output.append({
                        "model": model_name,
                        "validation": validation_name,
                        "condition_completeness": cohort_name,
                        **metrics(subset),
                        "distinct_geometry_groups": len({
                            item["geometry_group"] for item in subset
                        }),
                    })
        return output

    cv_cohort_summaries = cohort_summaries(
        cv_predictions, "leave_one_geometry_group_out"
    )
    holdout_cohort_summaries = cohort_summaries(
        holdout_predictions, "selected_geometry_group_holdout"
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    cv_fields = ["job_id", "file", "geometry_group", "model",
                 "actual_s", "raw_predicted_s", "predicted_s", "prediction_status",
                 "error_s", "absolute_percentage_error_pct", "condition_completeness",
                 "missing_condition_fields"]
    with (args.output_dir / "grouped_cv_predictions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=cv_fields)
        writer.writeheader()
        writer.writerows(cv_predictions)

    holdout_fields = cv_fields + [
        "runtime_source", "measurement_method", "jct_condition_resolved"
    ]
    with (args.output_dir / "holdout_predictions.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=holdout_fields)
        writer.writeheader()
        writer.writerows(holdout_predictions)

    result = {
        "status": "experimental_central_dataset_grouped_validation_only",
        "model_version": 2,
        "alpha": ALPHA,
        "source_ledgers": {
            "production": str(args.production_ledger),
            "geometry": str(args.geometry_ledger),
            "geometry_extraction_version": version,
        },
        "joined_observations": len(rows) + len(holdout_rows),
        "training_observations": len(rows),
        "geometry_groups": len(groups),
        "job_ids": [row["job_id"] for row in rows],
        "holdout_job_ids": [row["job_id"] for row in holdout_rows],
        "requested_holdout_job_ids": sorted(requested_holdout_ids),
        "holdout_summaries": holdout_summaries,
        "condition_completeness": {
            "training_observations": dict(Counter(row["condition_completeness"] for row in rows)),
            "training_geometry_groups": {
                cohort: len({row["geometry_group"] for row in rows if row["condition_completeness"] == cohort})
                for cohort in sorted({row["condition_completeness"] for row in rows})
            },
            "holdout_observations": dict(Counter(row["condition_completeness"] for row in holdout_rows)),
            "holdout_geometry_groups": {
                cohort: len({row["geometry_group"] for row in holdout_rows if row["condition_completeness"] == cohort})
                for cohort in sorted({row["condition_completeness"] for row in holdout_rows})
            },
            "required_fields": ["machine", "material_family", "material_thickness_mm", "actual_loaded_lcf_profile", "jct_curves", "optim_vectors"],
            "cohort_validation_metrics": {
                "grouped_cross_validation": cv_cohort_summaries,
                "selected_holdout": holdout_cohort_summaries,
            },
        },
        "holdout_model_exclusions": holdout_model_exclusions,
        "skipped_rows": skipped,
        "condition_model": {
            "included": condition_ok,
            "confirmed_rows": len(condition_rows),
            "geometry_groups_by_machine_jct": {
                f"{machine}/JcT-{jct}": len(group_ids)
                for (machine, jct), group_ids in condition_groups.items()
            },
            "reason": None if condition_ok else
                "Insufficient confirmed JcT condition coverage across distinct geometries.",
        },
        "cross_validation": summaries,
        "fitted_models": fitted_models,
        "interpretation_limits": [
            "The research evaluator reads the production and geometry ledgers directly; no batch-summary or audit CSV is required.",
            "Target is complete machine-cycle runtime, not laser-on time.",
            "Repeated geometry groups are held out together.",
            "Geometry groups are connected components of explicit observation_group_id and exact ordered-path geometry_fingerprint; either source can join repeated geometry.",
            "The fingerprint is a strict source-geometry signature, not a general topological-equivalence detector.",
            "Condition completeness is a metadata audit: it requires machine, material family/thickness, an actual loaded LCF profile (not merely a catalogue candidate), and recorded JcT/Optim Vectors states.",
            "Condition-complete and condition-incomplete cohorts are reported separately; missing settings are never inferred from filenames.",
            "JcT and Optim Vectors are used only when independently confirmed in the production ledger.",
            "LCF Power/Speed are not yet model inputs; actual loaded profile remains distinct from catalogue candidates.",
            "Only rows with matching job IDs, source checksums and geometry quality 'ok' are included.",
            "Small cohorts and observational condition coverage make all results exploratory.",
            "Negative raw regression outputs are retained and flagged; clipped values are excluded from accuracy metrics rather than scored as zero-second estimates.",
            "No production estimator coefficients or source observations are modified.",
        ],
    }
    (args.output_dir / "runtime_v2_metrics.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )

    print("RUNTIME V2 — CENTRAL DATASET EXPERIMENT")
    print(f"Geometry extraction version: {version}")
    print(f"Joined observations: {len(rows) + len(holdout_rows)}")
    print(f"Training observations: {len(rows)}")
    print(f"Distinct geometry groups: {len(groups)}")
    print("Grouped CV — model / valid n / flagged negative / MAE s / MAPE % / median APE % / within 10%")
    for item in summaries:
        print(f"{item['model']} / {item['n']} / {item['negative_prediction_n']} / "
              f"{item['mae_s'] if item['mae_s'] is not None else float('nan'):.1f} / "
              f"{item['mape_pct'] if item['mape_pct'] is not None else float('nan'):.1f} / "
              f"{item['median_absolute_percentage_error_pct']:.1f} / "
              f"{item['within_10_percent_n']} ({item['within_10_percent_pct']:.1f}%)")
    if holdout_rows:
        print("\nIndependent holdout — model / valid n / flagged negative / MAE s / MAPE % / median APE % / within 10%")
        for item in holdout_summaries:
            if item["n"]:
                print(f"{item['model']} / {item['n']} / {item['negative_prediction_n']} / "
                      f"{item['mae_s'] if item['mae_s'] is not None else float('nan'):.1f} / "
                      f"{item['mape_pct'] if item['mape_pct'] is not None else float('nan'):.1f} / "
                      f"{item['median_absolute_percentage_error_pct']:.1f} / "
                      f"{item['within_10_percent_n']} ({item['within_10_percent_pct']:.1f}%)")
            else:
                print(f"{item['model']} / no eligible holdout predictions")
        if holdout_model_exclusions:
            print(f"Condition-model holdout exclusions: {len(holdout_model_exclusions)} "
                  "(JcT not independently confirmed).")
    if not condition_ok:
        print("Condition model: skipped — insufficient confirmed JcT coverage.")
    if skipped:
        print(f"Skipped joins/rows: {len(skipped)}")
        for item in skipped:
            print(f"  {item}")
    print(f"Outputs: {args.output_dir}")
    print("Research only; production estimator unchanged.")


if __name__ == "__main__":
    main()
