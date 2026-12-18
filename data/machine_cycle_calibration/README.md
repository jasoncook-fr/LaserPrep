# Machine-cycle calibration dataset (provisional; active data are 60W-only)

The active machine-cycle inputs in this directory are restricted to the 60W laser. The complete mixed-power transcription from the latest workbook is retained under `source_revisions/2026-12-18_time-v2/`; use that versioned snapshot when the 100W source data are needed for provenance or comparison.

## Timing convention

Every `duration_s` in the active `machine_cycle_observations.csv.gz` is a **complete machine-cycle duration**, including laser processing, head travel, machine movements and other overhead. It is not laser-on time and must not be converted directly into a physical laser speed.

## Active 60W files

- `machine_cycle_observations.csv.gz`: 98 measured 60W observations.
- `missing_conditions.csv.gz`: 34 planned 60W conditions whose duration cells are blank or contain spreadsheet calculation errors. They are intentionally separate from measured observations and must not be treated as zero.
- `material_color_speed_profiles.csv.gz`: 96 60W material/colour profile values. The experimenter confirmed these values are percentages; `profile_speed_unit` is `percent`.
- `dataset_manifest.json`: latest workbook SHA-256, 60W filter, import counts, timing scope and provisional status.
- `real_job_observations.csv`: separately supplied real-job observations; not controlled calibration data.

## Source and data handling

- Latest source workbook: `time-v2(1).xlsx`, SHA-256 `d4e2d993a3acd466966630a8b4f4b45a97e86710b907facf6b28473ceb961115`.
- The mixed-power re-import contains 195 measured observations (97 × 100W, 98 × 60W), 69 missing conditions (35 × 100W, 34 × 60W), and 192 profile rows (96 per machine). Its full data and 60W derivatives are retained in `source_revisions/2026-12-18_time-v2/`.
- Four cells were newly populated in the latest workbook: `same distance!N18` = 592 s, `N19` = 564 s, `N20` = 536 s, and `T42` = 1,855 s. The first three belong to 100W; T42 is included in the active 60W dataset.
- The user-confirmed correction at `same distance!N4` (907 s in source, normalized as 1,625 s) belongs to a 100W observation. It is documented in the mixed-power source revision and is not part of the active 60W files.
- The committed CSV snapshots are gzip-compressed; use `zcat file.csv.gz` to inspect them. The importer writes ordinary CSV files when regenerating from a workbook.
- The importer defaults to 60W. Use `--machine-power 100` for a 100W-only export or `--machine-power all` for a mixed-power archival export.
- Same-distance tests are the primary controlled geometry series: nominal 20,000 mm, with line/spline fractions and two point/segment-count conditions.
- Bad-distance tests are preserved for provenance but flagged `confounded_distance`; exclude them from default controlled summaries.
- Fill tests identify machine, nominal speed and scan direction, but do not state JcT. The normalized observations leave JcT blank.
- Material/thickness and full profile details are not attached to every controlled test; do not infer them. Profile JcT is copied from the workbook headers and does not establish JcT for separate fill tests.
- This dataset is provisional and is not merged into production runtime coefficients.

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

## Source-workbook reconciliation

A read-only interim comparison of selected original workbook cells, including source formulas and the separately documented N4 correction, is stored in `audit/source_reconciliation_interim.csv`. See `audit/README.md` for source identity, scope, limitations, and instructions for updating the reconciliation when additional experimental fields are supplied.

This is an audit artifact only. It is not estimator input and does not replace the source workbook or normalized observations.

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

Run the separate controlled-composition benchmark:

```bash
python tools/benchmark_cutting_composition_models.py
```

To include all recorded speed conditions:

```bash
python tools/benchmark_cutting_composition_models.py --speed all
```

Outputs are written to `data/machine_cycle_calibration/cutting_composition_model/`. This benchmark models complete-cycle duration for controlled 20,000 mm reference tests, separately by machine, JcT, speed and point/segment-count condition. It compares a constant condition mean against a linear spline-fraction fit using leave-one-out validation. It reports results both including and excluding the user-confirmed 1,625 s observation. It does not infer distance scaling or predict arbitrary SVG jobs.

### Experimental point/segment-count effect

Run the matched geometry-density diagnostic:

```bash
python tools/benchmark_point_count_effect.py
```

Outputs are written to `data/machine_cycle_calibration/point_count_analysis/`. It compares matched 20,000 mm, 100%-nominal-speed controlled cutting observations at 800 points / 400 segments and 1,600 points / 800 segments. Point count and segment count double together, so this is a combined geometry-density comparison, not an isolated point-count effect.

### Experimental distance-scaling study

A separate experiment has been prepared to measure how complete machine-cycle duration changes across multiple vector path lengths:

- Protocol and test matrix: `distance_scaling/experiment_plan.md`
- Observation schema and instructions: `distance_scaling/README.md`
- Empty data-entry file: `distance_scaling/observations.csv`
- Geometry generation: `python tools/generate_distance_scaling_geometries.py`
- Analysis command: `python tools/analyze_distance_scaling.py`

This study is separate from the workbook-derived observations. It has not been physically run; no distance-scaling measurements are present.

### Experimental job-level runtime candidate

Fit the first isolated job-level candidate against a batch runtime summary:

```bash
python tools/fit_empirical_runtime_candidate.py /path/to/batch_runtime_summary.csv
```

It selects complete vector-only jobs with known machine and JcT condition, no filled engraving, and no more than 50 mm of unmapped geometry. Predictors are cut length, vector length, total segment count, machine power, and the paired OPT/JcT condition. The current 17-job leave-one-job-out validation gives MAE about 301 s, RMSE 392 s, and mean error -4 s. Individual errors remain large, so this is not a validated booking estimator.

### Experimental runtime feature diagnostics

Compare cautious feature extensions without changing or selecting a production model:

```bash
python tools/diagnose_runtime_features.py /path/to/batch_runtime_summary.csv
```

Outputs are written to `data/machine_cycle_calibration/feature_diagnostics/`:

- `metrics.json`: leave-one-job-out and leave-one-condition-out scores.
- `cross_validation_predictions.csv`: individual held-out predictions and errors.

The diagnostic compares the current feature set against (1) separate total line and cubic segment counts, (2) cubic-segment fraction, and (3) material/thickness features on the subset where both metadata fields are known. Material/thickness comparisons use the same metadata-complete subset for baseline and extended models. All variants use a fixed ridge alpha of 1.0; this is a feature diagnostic, not hyperparameter tuning.

The batch summary has only 17 eligible vector-only jobs across three observed machine conditions, with just two 60W OPT_OFF jobs and no 100W OPT_OFF jobs. Material and thickness are also sparse and unevenly represented. Treat cross-validation as exploratory. No feature variant is automatically promoted, no coefficients are changed, and production estimation remains untouched.

### Real-job geometry/runtime rate diagnostic

Run the descriptive analysis of complete-cycle runtime against operation lengths and segment density:

```bash
python tools/analyze_real_job_geometry_rates.py /path/to/batch_runtime_summary.csv
```

Outputs are written to `data/machine_cycle_calibration/real_job_rate_diagnostics/`:

- `metrics.json`: overall geometry/runtime correlations, per-condition ratio summaries, and repeated-geometry comparisons.
- `job_diagnostics.csv`: per-job cut/vector lengths, segment density, and complete-cycle ratios.

The analysis uses the same eligible 17 complete vector-only jobs. Seconds per kilometre are **whole-cycle descriptive ratios**, not physical cutting or vector speeds; the runtime includes both blue cutting and green vector work. Condition groups are small and uneven, so this is a diagnostic only. It does not select a model or change production estimation.

### Experimental SVG structure and operation-distribution diagnostics

Run:

```bash
python tools/diagnose_svg_structure_runtime.py /path/to/batch_runtime_summary.csv
```

Outputs are written to `data/machine_cycle_calibration/svg_structure_diagnostics/`:

- `metrics.json`: discovered geometry/operation columns and their exploratory correlations with cross-validated absolute prediction error.
- `cross_validation_structure_errors.csv`: held-out predictions joined to job structure metadata.
- `structure_comparison_by_job.csv`: baseline and additive prediction errors side by side.
- `job_structure_features.csv`: one row per eligible job with discovered numeric structure/operation fields.

The script discovers numeric batch-summary columns whose names suggest SVG paths, elements, segments, curves, colours, layers, fills, or operations. This is intentionally heuristic; inspect the discovered field names and their definitions before interpreting them. It does not assume that a colour or layer is necessarily a machine operation. It uses the same eligible vector-only jobs and cross-validation folds as the existing candidates. It does not add features to either model, tune coefficients, or change production estimation. With 17 jobs, correlations are exploratory only.

### Experimental job-level runtime error diagnostics

Run the cross-validated per-job diagnostic:

```bash
python tools/diagnose_job_runtime_errors.py /path/to/batch_runtime_summary.csv
```

Outputs are written to `data/machine_cycle_calibration/job_error_diagnostics/`:

- `metrics.json`: error-feature rank correlations and descriptive error summaries by condition and material/thickness group.
- `cross_validation_job_errors.csv`: each held-out prediction joined to its job geometry and available material metadata.
- `model_comparison_by_job.csv`: side-by-side baseline/additive errors for each job and validation method.
- `difficult_jobs.csv`: jobs with large errors from both models.
- `job_geometry_metadata.csv`: one row per eligible job with the geometry and metadata features used in the diagnostic.

The diagnostic rebuilds leave-one-job-out and leave-one-condition-out predictions; it does not use in-sample fitted errors. It examines cut/vector proportions, total path length, segment density, cubic fraction, machine condition, and available material/thickness labels. With only 17 eligible jobs, correlations and metadata-group differences are exploratory and cannot establish causal effects. No model is selected, tuned, or promoted; production estimation remains unchanged.

### Experimental additive runtime decomposition

Compare a deliberately simple additive candidate against the existing job-level ridge baseline:

```bash
python tools/compare_decomposed_runtime_models.py /path/to/batch_runtime_summary.csv
```

The candidate models complete-cycle duration as separate cut-length and vector-length contributions, plus regularized adjustments for the four valid paired machine/OPT conditions (60W/100W × JcT ON/OFF). The condition labels represent the paired OPT/JcT states; they are not independent settings. The condition features use 60W/JcT ON as the reference and three indicator variables for the other conditions, avoiding four redundant indicators alongside an intercept.

Outputs are written to `data/machine_cycle_calibration/decomposition_comparison/`:

- `metrics.json`: same-fold leave-one-job-out and leave-one-condition-out scores for the baseline and additive candidate, per-condition scores, and full-data fitted terms.
- `cross_validation_predictions.csv`: individual held-out predictions for both models.
- `condition_metrics.csv`: validation errors grouped by model, validation method and held-out machine condition.

All variants use fixed ridge alpha 1.0. The cut/vector coefficients are empirical complete-cycle contributions, not physical laser-on speeds. Condition adjustments are regularized differences relative to the reference condition; the intercept is an observational term, not independently measured machine overhead. These terms may absorb material, thickness, driver-profile and other job differences. The dataset has only 17 eligible jobs across three observed conditions, so this is exploratory. No candidate is automatically selected and production estimation is unchanged.
