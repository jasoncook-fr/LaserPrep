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

Choose and record one setting for each of the following before starting:

- Machine power (for example, 100W).
- JcT state (ON or OFF).
- Nominal speed percentage.
- Material and thickness, if the test uses a material.
- Any other machine/software setting that can affect cycle time.

Do not change these between cells in this first pass. The protocol does not prescribe which JcT state or speed to choose.

## Geometry controls

- Keep point_count and segment_count identical across the three lengths within a composition, if the geometry-generation method permits it.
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
