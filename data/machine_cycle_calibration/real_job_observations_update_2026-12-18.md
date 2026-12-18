# Real-job observation update — 2026-12-18

## Corrected reruns: CB-1.5 job

The user supplied two rerun SVGs for the same job geometry. These are recorded in `real_job_observations.csv` as separate real-job observations, not as controlled calibration tests.

| Observation | Optimization | Complete machine-cycle duration |
|---|---:|---:|
| `52m52s_60W_CB-1.5_OPT_OFF.svg` | OFF | 3,172 s (52:52) |
| `25m22s_60W_CB-1.5_OPT_ON.svg` | ON | 1,522 s (25:22) |

### Geometry/source checks

- Both files are 1000 × 600 mm SVG documents.
- Each contains 549 SVG path elements.
- Neither file contains filled paths.
- The path data are identical between the two files. SHA-256 of the concatenated path-data strings: `f1633df395499ea648da0f19621bfd409ba96cfde32cb8d607383779de0c0598`.
- Source SVG file SHA-256 values are recorded in `real_job_observations.csv`.

### Metadata limitations

- The filenames identify the material as `CB-1.5`, but the embedded SVG layer label reads `LAGESSE Kim - CB 1mm - PLANCHE 1 - A0`. Thickness is therefore left blank rather than choosing one conflicting value.
- The OPT_ON file's embedded Sodipodi document name still ends in `OPT_OFF.svg`. The supplied filename and user's explicit run identification are used for the observation's optimization condition; the embedded document name is noted as stale metadata.
- Driver power, driver speed, PPI, and run date were not supplied and remain blank.
- Path element count is recorded, but detailed segment counts and colour-specific path lengths have not been calculated for these files.

## Superseded observations

The two original observations named `26m00s_60W_CB-1.5_OPT_ON.svg` and `26m00s_60W_CB-1.5_OPT_OFF.svg` are superseded by these reruns and are excluded from the current real-job observation table. They must not be used in analysis as valid measured durations.

## Interpretation

The OPT_ON rerun is 1,650 s (27:30) shorter than the OPT_OFF rerun, a 52.0% reduction relative to the OPT_OFF duration. The two files have matching path data, which supports a same-geometry comparison. This remains a single pair of real-job observations: it is not a controlled calibration experiment, and the result alone does not establish a general optimization factor.

No calibration coefficients or production estimator behavior are changed by this documentation.
