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

~~~bash
python tools/analyze_cutting_rate_models.py
~~~

By default this analyses the 100% speed same-distance tests. To include all recorded speed conditions:

~~~bash
python tools/analyze_cutting_rate_models.py --speed all
~~~

Outputs are written to data/machine_cycle_calibration/cutting_rate_analysis/:
- condition-level complete-cycle summaries;
- descriptive duration-versus-spline-fraction fits, both including and excluding the user-confirmed 1,625 s observation;
- matched 800-point versus 1,600-point comparisons;
- a comparison reproducing the legacy bad-distance rate calculation against same-distance effective complete-cycle ratios;
- a Markdown interpretation report and metrics JSON.

The fitted composition curves are descriptive complete-cycle models at fixed nominal distance. Their intercepts are not independently measured overhead, and their slopes are not independent physical line/spline cutting speeds. This analysis does not modify the estimator.
