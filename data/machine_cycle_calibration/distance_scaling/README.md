# Distance-scaling experiment (provisional)

**Status: experimental infrastructure only.** This dataset is separate from the workbook-derived calibration observations. It is not read by the production estimator and does not change any production coefficients.

## Purpose

Measure how **complete machine-cycle duration** changes with vector path length under controlled conditions. The measured duration includes laser processing, head travel, machine movements and other overhead. Results must not be described as laser-on speed.

The existing controlled cutting series holds nominal path length at 20,000 mm. It therefore cannot establish how cycle duration scales with path length. This experiment introduces multiple path lengths while recording geometry complexity and composition so that unlike conditions are not silently pooled.

## Files

- `observations_template.csv`: one row per timed run. Duplicate the template row for each repetition; assign a unique `observation_id`.
- `observations.csv`: the destination for new measurements. It is intentionally not pre-populated with invented or zero-valued observations.
- `experiment_plan.md`: first test matrix and workshop protocol.
- `../../../tools/generate_distance_scaling_geometries.py`: reproducibly generates the nine SVG test geometries and a randomized run manifest.
- `geometries/`: local output directory created by the generator; SVGs are blue cut paths sized for the 1000 × 600 mm bed.
- `../../../tools/analyze_distance_scaling.py`: validates observations and, when enough data exists, compares proportional and affine complete-cycle models.

Blank optional values mean unknown/not recorded. They are never interpreted as zero.

## Measurement fields

- `target_path_length_mm`: intended path length for the test geometry.
- `measured_path_length_mm`: path length measured from the actual vector geometry used for the run. This is the preferred model predictor.
- `line_fraction` and `spline_fraction`: fractions of measured path length, each between 0 and 1 and summing to approximately 1.
- `point_count` and `segment_count`: record the actual geometry complexity for every run. Do not assume these remain constant when geometry is regenerated.
- `duration_s`: measured complete machine-cycle duration in seconds.\n- `material` and `thickness_mm`: material profile and thickness.\n- `driver_power_pct`, `driver_speed_value`, `ppi`: the actual manually loaded proprietary-driver settings for the blue cutting colour. These must be recorded independently of `nominal_speed_pct`, which is a calibration-series label, not the driver speed value.
- `geometry_id` and optional `geometry_sha256`: identify the exact geometry, allowing repeated machine runs to be distinguished from regenerated geometry.

Use the same geometry file for repeated runs at a given condition where possible. If the geometry is regenerated, record a new ID/hash and verify its measured length and complexity.

## Initial proposed matrix

The first pass should use one supported machine condition, one fixed material profile, manually selected blue-layer power/speed/PPI, and fixed point/segment counts across lengths. Test three compositions separately:

- 100% line
- 50% line / 50% spline
- 100% spline

At each composition, use target path lengths of 5,000, 10,000 and 20,000 mm. This gives nine condition cells. Ideally perform at least two repetitions per cell; three are preferable where practical.

The first pass is locked to **100W_OPT_ON**, using the blue cut layer and the loaded **CB_2mm** profile: 50% power, driver speed 90, 500 PPI. The corresponding loaded 60W CB_2mm blue profile is 100% power, driver speed 12.6, 500 PPI. These values are manually selected in the print interface; SVGs do not set them. `nominal_speed_pct=100` is a calibration label and is not the proprietary driver speed. OPT_ON means Vector Optimization and JcT are both ON; OPT_OFF means both are OFF. The only four valid machine conditions are 60W_OPT_ON, 60W_OPT_OFF, 100W_OPT_ON and 100W_OPT_OFF. These are one combined condition, not independent settings. Keep these fixed throughout the first pass. Do not combine data from different settings into one fit. The selected complexity is the workbook's established **800-point / 400-segment** calibration condition. Here, `point_count=800` is the workbook's calibration label; it is not the literal number of SVG coordinate pairs, because cubic Bézier commands include control points.

If point_count or segment_count changes between lengths, the analysis will keep those observations in separate condition groups. This is deliberate: the effect of path length must not be confounded with a change in geometry complexity.

## Generate the test files

From the repository root:

```bash
python tools/generate_distance_scaling_geometries.py
```

The default command writes nine SVGs and `geometry_manifest.csv` under `geometries/`, with three randomized timed-run entries per geometry (27 runs total). To prepare two repeats instead:

```bash
python tools/generate_distance_scaling_geometries.py --repeats 2
```

The default is `100W_OPT_ON`. To generate one of the other supported conditions, select the machine power and combined OPT state explicitly. For example:

```bash
python tools/generate_distance_scaling_geometries.py --machine-power 60 --opt OFF --output-dir data/machine_cycle_calibration/distance_scaling/geometries/60W_OPT_OFF
```

Use a separate output directory for each machine condition so that one condition's SVGs and manifest do not overwrite another's. The default output directory is for the default `100W_OPT_ON` run.

Valid pairs are only `60W_OPT_ON`, `60W_OPT_OFF`, `100W_OPT_ON` and `100W_OPT_OFF`. The generator rejects other machine powers or OPT states.

The manifest contains the geometry length, measured line/spline fractions, calibration point/segment labels, geometry ID, SHA-256, source filename, and a reproducible randomized run order. To add its 27 run rows to the observations file, run this once from the repository root:

```bash
tail -n +2 data/machine_cycle_calibration/distance_scaling/geometries/geometry_manifest.csv >> data/machine_cycle_calibration/distance_scaling/observations.csv
```

Do not append it a second time, or duplicate observation IDs will result. Fill in `test_date` and `duration_s` as runs are completed. Keep the same SVG file for all repeats of a geometry.

The generated SVGs use a physical page size of 1000 × 600 mm and a point-based viewBox because LaserPrep's SVG geometry importer converts SVG user units from points to millimetres. Each file contains one continuous blue cut path. Check one file in Inkscape and in the machine software before running the full series.

## Run

From the repository root:

```bash
python tools/analyze_distance_scaling.py
```

The script reads `observations.csv` in this directory, validates the schema, and writes:

- `analysis/validation_report.md`
- `analysis/condition_summary.csv`
- `analysis/model_comparison.csv`
- `analysis/held_out_length_predictions.csv`

If `observations.csv` is absent or contains only the header, the script reports that there are no measurements yet and exits without fabricating data.

## Models compared

For each matched condition (machine power, OPT condition, nominal speed label, composition, point count, segment count, material, thickness, driver power, driver speed value and PPI), the script compares:

1. **Proportional:** cycle time = rate × measured path length.
2. **Affine:** cycle time = fixed component + rate × measured path length.

Both are descriptive complete-cycle models. The affine intercept is a fitted aggregate component, not a separately measured machine overhead.

Validation holds out an entire path-length level at a time, rather than a single repeated run. At least three distinct measured path lengths are required for leave-one-length-level-out scoring. The report states when data are insufficient. No nonlinear model is fitted in this first experiment; three length levels are not enough to justify one.

## Interpretation cautions

- A good fit does not prove a physical laser speed. Complete-cycle duration includes travel and overhead.
- Repeats at one length estimate repeatability; they do not substitute for distinct length levels.
- The model is only evaluated within matched recorded conditions. It does not extrapolate to other materials, thicknesses, settings, or geometry complexities.
- Inspect validation errors and condition counts before considering any future estimator use.
- Nothing in this experiment updates production runtime estimates.
