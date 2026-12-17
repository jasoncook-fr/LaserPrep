# Laser Cut Time Calibration Dataset

This directory is the persistent calibration ledger for developing a practical cutting-time estimator for the LaserPrep workflow and the 60W and 100W CO2 laser cutters.

## Data pipeline and future observations

See [DATA_PIPELINE.md](DATA_PIPELINE.md) for the authoritative source-data map, current estimator-input audit, SVG intake procedure, validation commands, provenance rules, and model-promotion workflow. New production runs should enter through [intake/](intake/); preserve exact SVGs in [source_svgs/](source_svgs/) whenever possible. The production ledger is append-only in practice: one row per actual machine execution, with stable IDs and source checksums. New observations do not automatically change estimator coefficients.

Validate the ledgers before analysis:

```bash
python tools/validate_cut_time_datasets.py
python tools/validate_cut_time_datasets.py --intake path/to/intake.csv
python tools/append_production_runtime_observations.py path/to/intake.csv
# Review the dry run, then explicitly append:
python tools/append_production_runtime_observations.py path/to/intake.csv --apply

# Extract versioned geometry from exact SVGs (dry-run first):
python tools/extract_production_job_geometry.py --archive /path/to/new_source_archive.zip --job-id JOB-0030
python tools/extract_production_job_geometry.py --archive /path/to/new_source_archive.zip --job-id JOB-0030 --apply

# Run the research evaluator directly from the central ledgers:
python tools/evaluate_runtime_v2.py
```

## Dataset streams

- **Production jobs**: real SVG jobs with measured runtime and LaserPrep geometry metrics when available. Stored in `production_jobs_master.csv`.
- **Controlled tests**: deliberately designed tests used to isolate machine/settings/geometry effects. Stored in `controlled_tests_master.csv`.

Both streams are useful, but they are not interchangeable. Keep source, test context, uncertainty and original observations. Do not combine them blindly or count duplicate observations as independent samples.

## Data handling principles

1. Preserve measured times as ground truth; don't replace them with calculated values.
2. Never silently infer missing fields; blanks mean unknown/not captured.
3. Record machine (60W/100W), material, profile and profile adjustments where known.
4. Record **Optim. Vectors** and **JcT Courbes** independently as ON/OFF/unknown.
5. Keep controlled and production observations distinguishable.
6. Keep provisional records marked until geometry and metadata are verified.
7. Maintain raw source files separately when possible; normalized CSVs are working data, not a replacement for source evidence.
8. Assign stable unique IDs: `JOB-####` for production and `CAL-####` for controlled tests.
9. Schema changes should be documented and backward-compatible where practical.
10. Model development must include validation against withheld real jobs, not only fitting to calibration tests.

## Files

- `production_jobs_master.csv`
- `production_job_geometry_features.csv` (versioned derived geometry, keyed by job ID and extraction version)
- `tools/extract_production_job_geometry.py` (LaserPrep-parser-based, dry-run-first geometry extraction)
- `tools/evaluate_runtime_v2.py` (research-only evaluator consuming the production and geometry ledgers directly)
- `controlled_tests_master.csv`
- `README.md`
- `DATA_DICTIONARY.md`
- `DATA_COLLECTION.md`
- `SCHEMA_EVOLUTION.md`

## Workflow for new observations

When new data arrives, inspect existing records, normalize it, assign the next ID, preserve provenance and uncertainties, update this repository, and summarize what changed. Periodically audit inconsistencies and validate estimates against actual jobs.

## Current limitations

Some production records are incomplete. Several jobs remain provisional pending geometry or metadata extraction. Some controlled tests contain limited experimental context (e.g. fill orientation details or time formatting ambiguity in the source workbook); retain these limitations in analysis rather than treating them as resolved.

## Paired production observation (2026-11-19)

JOB-0014 (100W, 28:53) and JOB-0015 (60W, 26:00) record the same LaGesse SVG geometry, using CB-1.5 and both optimization options ON. Geometry was verified identical: 16,950.816 mm blue straight cutting and 43,210.096 mm green vector engraving; 549 paths total (28 blue, 521 green). These actual durations are ground truth. Subtracting provisional straight-cut estimates (~356.8 s for 100W and ~358.5 s for 60W) leaves residuals of ~1,376.2 s and ~1,201.5 s respectively. Those residuals include engraving and machine/job overhead and must not be treated as measured engraving-only times or generalized coefficients. Source SVGs are referenced by filename; the files themselves were analyzed in-session.


## Source workbook normalization

The original workbook should be imported with:

```bash
python tools/import_machine_cycle_workbook.py /path/to/time.xlsx
```

The importer writes four files in this directory:

- `machine_cycle_observations.csv`: measured controlled, confounded-distance, and fill observations.
- `missing_conditions.csv`: planned conditions with blank or unavailable durations.
- `material_color_speed_profiles.csv`: material/color profile speed values.
- `dataset_manifest.json`: source hash, counts, timing scope, and explicit correction history.

The source workbook stores many measured durations as Excel formulas without cached values. The importer therefore evaluates only arithmetic formulas composed of numeric constants and +, -, *, /. It does not evaluate cell references or Excel functions. Unsupported formulas are rejected rather than guessed.

The workbook currently normalizes to 191 measured observations, 73 missing conditions, and 192 material/color profile values. The `same distance` series supplies the controlled 20,000 mm cutting observations. The `bad distance` series remains marked as confounded and must not be used as a clean distance-scaling calibration.

The documented correction at `same distance!N4` is applied only after verifying that the source formula evaluates to 907 seconds; the normalized observation is 1,625 seconds and carries an explicit correction note. The original workbook is never modified.

All recorded durations are complete machine-cycle times, not laser-on times. No production estimator coefficients are changed by importing this workbook.


## 2026-12-17: Bézier / Optim. Vectors experiment

The full-file experiment `BEZIER-OPT-001` is archived in `experiments/`. It compares
the original cubic-Bézier SVG and a 0.05 mm flattened variant under Optim. Vectors ON
and OFF, with JcT Courbes ON and the 100W Carton gris 2mm LCF profile. All four
durations are actual machine execution times. The original-file baselines are linked
to production observations JOB-0020 and JOB-0021; the flattened variants remain
experiment-only.

The source filename's embedded 8m53 runtime was traced to a separate run using the
Carton bois 2mm profile (JOB-0019). The Carton gris OPT_ON measurement is 14m23.
Do not infer runtime or profile from the filename.
