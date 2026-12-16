# Machine-cycle calibration dataset (provisional)

This directory contains a normalized transcription of the current, incomplete workbook supplied for the LaserPrep booking-estimator experiment.

## Timing convention

Every `duration_s` in `machine_cycle_observations.csv.gz` is a **complete machine-cycle duration**, including laser processing, head travel, machine movements and other overhead. It is not laser-on time and must not be converted directly into a physical laser speed.

## Files

- `machine_cycle_observations.csv.gz`: the 191 cells that contain numeric measured durations.
- `missing_conditions.csv.gz`: the 73 planned test conditions whose duration cells are blank or contain spreadsheet calculation errors. They are intentionally separate from measured observations and must not be treated as zero.
- `material_color_speed_profiles.csv.gz`: 192 material/colour/machine profile values. The experimenter confirmed these values are percentages; `profile_speed_unit` is `percent`.
- `dataset_manifest.json`: workbook SHA-256, import counts, timing scope and provisional status.

## Data handling

- The committed CSV snapshots are gzip-compressed; use `zcat file.csv.gz` to inspect them or `gzip -dk file.csv.gz` to unpack a local copy. The importer writes ordinary CSV files when regenerating from a workbook.
- The original workbook is not modified or stored here. Keep it as the source record.
- The importer applies one explicit, user-confirmed correction: `same distance` cell `N4` is normalized as **1625 s**, replacing the erroneous **907 s** in the workbook. The observation is marked `user_confirmed_correction`; the source workbook itself is left untouched.
- `same distance` tests are the primary controlled geometry series: nominal 20,000 mm, with line/spline fractions and two point/segment-count conditions.
- `bad distance` tests are preserved for provenance but are flagged by their `bad_distance` series name. Their reported distance changes with spline fraction, so default summaries exclude them.
- Fill tests identify machine, nominal speed and scan direction, but do not state JcT. The normalized observations leave JcT blank.
- Material/thickness and full profile details are not attached to every controlled test; do not infer them.
- The profile table's JcT values are copied from its headers (100W ON, 60W OFF); these do not establish the JcT state of the separate fill tests.

## Additional real-job observations

- `real_job_observations.csv` records separately supplied real-job SVG observations, including the source-file SHA-256, filename-derived complete-cycle duration, machine condition, layer label, and geometry measurements.
- These are **not controlled calibration observations**. Do not merge them into the same-distance, point-count, or distance-scaling experiments without checking that the required conditions and metadata match.
- Unknown driver power, driver speed, PPI, date, and other settings remain blank. A thickness value is recorded only where explicitly indicated by the SVG layer label, with that provenance noted.
- Geometry lengths are derived from SVG path data. Blue and green are reported separately; the table does not infer that every non-blue path is cut.
- The raw SVG remains the source artifact supplied with the conversation; the table stores its SHA-256 so a retained copy can be verified.

## Re-import when the workbook is complete

Install the optional importer dependency and run from the repository root:

```bash
python -m pip install -r tools/requirements-machine-cycle-import.txt
python tools/import_machine_cycle_workbook.py /path/to/completed-workbook.xlsx
```

The importer rewrites the normalized CSVs and manifest from the workbook. Save the completed workbook separately and preserve its original copy. Review the generated manifest and analysis before using the data in any model.

## Analysis

```bash
python tools/analyze_machine_cycle_calibration.py
```

This produces descriptive condition summaries and fill-area regressions under `analysis/`. It does not update production runtime coefficients.

### Cutting-rate model comparison

Run the separate cutting-rate diagnostic:

```bash
python tools/analyze_cutting_rate_models.py
```

By default this analyses the 100% speed same-distance tests. To include all recorded speed conditions:

```bash
python tools/analyze_cutting_rate_models.py --speed all
```

Outputs are written to `data/machine_cycle_calibration/cutting_rate_analysis/`. This diagnostic reproduces the legacy bad-distance rate calculation and compares it with controlled same-distance effective complete-cycle ratios. It also produces descriptive duration-versus-spline-fraction fits and matched point-count comparisons. These are not physical laser-on speeds and do not modify the estimator.

### Experimental cutting composition benchmark

Run the next isolated experiment:

```bash
python tools/benchmark_cutting_composition_models.py
```

To include all recorded speed conditions:

```bash
python tools/benchmark_cutting_composition_models.py --speed all
```

Outputs are written to `data/machine_cycle_calibration/cutting_composition_model/`:

- `model_group_summary.csv`: condition-specific linear composition fits and validation metrics.
- `leave_one_out_predictions.csv`: held-out predictions from a constant-condition baseline and a linear spline-composition model.
- `analysis_report.md` and `metrics.json`: scope, dataset selection and aggregate validation results.

This benchmark is deliberately narrow: it models complete-cycle duration for the controlled 20,000 mm reference tests, separately by machine, JcT, speed and point/segment-count condition. It compares a constant condition mean against a linear spline-fraction fit using leave-one-out validation. It reports results both including and excluding the user-confirmed 1,625 s observation.

It does **not** infer a distance-scaling law, a continuous point-count law, physical laser-on speeds, or predictions for arbitrary SVG jobs. It is not connected to production runtime estimation and does not change any estimator coefficients.

### Experimental point/segment-count effect

Run the matched geometry-density diagnostic:

```bash
python tools/benchmark_point_count_effect.py
```

Outputs are written to `data/machine_cycle_calibration/point_count_analysis/`. The analysis compares matched 20,000 mm, 100%-nominal-speed controlled cutting observations at 800 points / 400 segments and 1,600 points / 800 segments. It reports each of the four valid machine conditions and each line/spline composition separately, with the corrected 1,625 s observation included in the primary results and excluded only in a sensitivity summary.

Point count and segment count double together in this workbook, so this is a combined geometry-density comparison, not an isolated point-count effect. Durations are complete machine-cycle times. No production coefficients or runtime pathways are changed.

### Experimental distance-scaling study

A separate experiment has been prepared to measure how complete machine-cycle duration changes across multiple vector path lengths:

- Protocol and test matrix: `distance_scaling/experiment_plan.md`
- Observation schema and instructions: `distance_scaling/README.md`
- Empty data-entry file: `distance_scaling/observations.csv`
- Geometry generation: `python tools/generate_distance_scaling_geometries.py` (nine SVGs plus randomized run manifest)
- Analysis command: `python tools/analyze_distance_scaling.py`

This study is separate from the workbook-derived observations and from production estimation. The first pass is fixed at 100W_OPT_ON (Vector Optimization and JcT both ON), 100% speed, blue cut layer, and the 800-point/400-segment calibration label. The only supported machine conditions are 60W_OPT_ON, 60W_OPT_OFF, 100W_OPT_ON and 100W_OPT_OFF. The generator creates 5,000, 10,000 and 20,000 mm geometries for line, mixed and spline compositions, plus a randomized three-repeat run manifest. The analysis compares proportional and affine complete-cycle models, validates by holding out entire path-length levels, and keeps different machine/settings/composition/point-count/segment-count/material/thickness conditions separate. No measurements or production coefficients are supplied by this infrastructure.


### Experimental job-level runtime candidate

The first job-level candidate is isolated from production code. Fit and evaluate it against a batch runtime summary:

```bash
python tools/fit_empirical_runtime_candidate.py /path/to/batch_runtime_summary.csv
```

The candidate currently selects complete vector-only jobs with known machine and JcT condition, no filled engraving, and no more than 50 mm of unmapped geometry. It uses cut length, vector length, total segment count, machine power, and the paired OPT/JcT condition as predictors. It fits a standardized ridge regression and reports leave-one-job-out validation. The 50 mm allowance retains two otherwise complete jobs with only a small unmapped remainder; jobs with unmeasured fill are excluded.

On the current 17 eligible jobs, leave-one-job-out MAE is approximately 301 s, RMSE 392 s, and mean signed error -4 s. This is better than the prior estimator's 454 s MAE on the same 17 paired jobs, but individual errors remain large (including an approximately 15-minute miss). This is a small, mixed-material dataset and the model has no filled-engraving support. It is an experimental comparison, not a validated booking estimator.

The workbook's controlled same-distance data remains a separate source of component-level evidence: it captures cutting composition and geometry-density effects at the 20,000 mm reference distance. It does not establish a general distance-scaling law. The candidate therefore does not claim to have resolved arbitrary distance scaling, material/thickness effects, fill estimation, or causal separation of Vector Optimization from JcT. The model JSON is a generated local artifact and is not committed; no production coefficients or estimator pathways are changed.
