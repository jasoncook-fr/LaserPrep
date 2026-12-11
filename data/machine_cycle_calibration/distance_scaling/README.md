# Distance-scaling experiment (provisional)

**Status: experimental infrastructure only.** This dataset is separate from the workbook-derived calibration observations. It is not read by the production estimator and does not change any production coefficients.

## Purpose

Measure how **complete machine-cycle duration** changes with vector path length under controlled conditions. The measured duration includes laser processing, head travel, machine movements and other overhead. Results must not be described as laser-on speed.

The existing controlled cutting series holds nominal path length at 20,000 mm. It therefore cannot establish how cycle duration scales with path length. This experiment introduces multiple path lengths while recording geometry complexity and composition so that unlike conditions are not silently pooled.

## Files

- `observations_template.csv`: one row per timed run. Duplicate the template row for each repetition; assign a unique `observation_id`.
- `observations.csv`: the destination for new measurements. It is intentionally not pre-populated with invented or zero-valued observations.
- `experiment_plan.md`: proposed first test matrix and workshop protocol.
- `../../../tools/analyze_distance_scaling.py`: validates observations and, when enough data exists, compares proportional and affine complete-cycle models.

Blank optional values mean unknown/not recorded. They are never interpreted as zero.

## Measurement fields

- `target_path_length_mm`: intended path length for the test geometry.
- `measured_path_length_mm`: path length measured from the actual vector geometry used for the run. This is the preferred model predictor.
- `line_fraction` and `spline_fraction`: fractions of measured path length, each between 0 and 1 and summing to approximately 1.
- `point_count` and `segment_count`: record the actual geometry complexity for every run. Do not assume these remain constant when geometry is regenerated.
- `duration_s`: measured complete machine-cycle duration in seconds.
- `geometry_id` and optional `geometry_sha256`: identify the exact geometry, allowing repeated machine runs to be distinguished from regenerated geometry.

Use the same geometry file for repeated runs at a given condition where possible. If the geometry is regenerated, record a new ID/hash and verify its measured length and complexity.

## Initial proposed matrix

The first pass should use one machine-power setting, one JcT state, one nominal speed, and fixed point/segment counts across lengths. Test three compositions separately:

- 100% line
- 50% line / 50% spline
- 100% spline

At each composition, use target path lengths of 5,000, 10,000 and 20,000 mm. This gives nine condition cells. Ideally perform at least two repetitions per cell; three are preferable where practical.

The exact machine power, JcT state and speed are intentionally left for the operator to select and record. Keep these fixed throughout the first pass. Do not combine data from different settings into one fit.

If point_count or segment_count changes between lengths, the analysis will keep those observations in separate condition groups. This is deliberate: the effect of path length must not be confounded with a change in geometry complexity.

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

For each matched condition (machine power, JcT, speed, composition, point count, segment count, and optional material/thickness), the script compares:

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
