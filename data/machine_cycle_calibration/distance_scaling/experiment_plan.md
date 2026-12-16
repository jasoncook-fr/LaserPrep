# First distance-scaling test plan

## Objective

Establish whether complete machine-cycle duration is better described by a proportional or affine relationship with measured vector path length, under controlled machine and geometry conditions.

## Proposed matrix

| Composition | Target path length (mm) |
|---|---:|
| 100% line | 5,000 / 10,000 / 20,000 |
| 50% line, 50% spline | 5,000 / 10,000 / 20,000 |
| 100% spline | 5,000 / 10,000 / 20,000 |

This is nine distinct geometry conditions. Aim for three timed repetitions per condition (27 runs); two repetitions per condition (18 runs) is a workable minimum for an initial exploratory pass.

## Hold constant

The first pass is locked to:

- Machine condition: **100W_OPT_ON**.
- OPT_ON means **Vector Optimization ON and JcT ON**.
- Nominal speed: **100%**.
- Laser layer: **blue cut**.

The only supported machine conditions are **60W_OPT_ON**, **60W_OPT_OFF**, **100W_OPT_ON**, and **100W_OPT_OFF**. OPT_OFF means Vector Optimization OFF and JcT OFF. No independent Vector Optimization/JcT combinations exist; do not record or model them separately.
- Calibration complexity: **800-point / 400-segment** label.
- Material profile: **CB_2mm**, 2 mm.\n- Blue cutting profile (100W): **50% power, driver speed 90, 500 PPI**.\n- Blue cutting profile (60W): **100% power, driver speed 12.6, 500 PPI**.\n- Record material, thickness, driver power, driver speed value and PPI separately. The nominal speed label of 100% is not the proprietary driver speed value.
- Keep all other machine/software settings unchanged and record any unavoidable changes.

Do not change these settings between cells. Do not treat the profile values as automatically configured by the SVG; they are manually selected in the proprietary print interface. The point-count value follows the workbook's calibration-series convention; it is not the literal number of SVG coordinate pairs.

## Geometry controls

Generate the nine SVGs and the randomized run manifest from the repository root:

```bash
python tools/generate_distance_scaling_geometries.py
```

The default is three repeats per geometry (27 timed runs); use `--repeats 2` for the minimum 18-run pass. The manifest supplies geometry IDs, hashes, measured lengths, line/spline fractions and run order. Use the same SVG for all repeats of a condition.

- Keep point_count and segment_count identical across the three lengths within a composition.
- Record the actual point and segment counts even if they differ.
- Measure and record actual vector path length from the generated geometry; do not rely only on the target length.
- Record line and spline fractions based on measured path length.
- Give each geometry a stable geometry_id. If available, record its SHA-256 hash.
- Use the same geometry for repeated machine runs. Do not overwrite or regenerate between repetitions without recording a new geometry ID.

## Timing

Record the complete machine-cycle duration, from the same operational start/end events for every run. Include the same machine movements and overhead consistently. Enter seconds as a positive number in duration_s. Do not enter minutes or laser-on-only time.

If a run is interrupted, anomalous, or otherwise unsuitable, retain the record and explain the issue in quality_flag and notes rather than silently deleting it. Do not enter zero for a missing measurement; leave the duration blank and explain why.

## Before running

1. Confirm the machine and software settings.
2. Confirm that geometry length, point count and segment count are measured from the final file sent to the machine.
3. Check that the three composition families are generated consistently.
4. Save the source geometry files and note their filenames in source_file.
5. Perform repetitions without changing settings.

The analysis script will keep records in separate groups when recorded settings, composition, point count, segment count, material or thickness differ.
