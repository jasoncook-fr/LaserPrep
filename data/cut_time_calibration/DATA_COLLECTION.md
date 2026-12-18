# Data Collection Protocol

## Active estimator scope

The active calibration datasets in this directory are scoped to the 60W machine only. New production observations and controlled tests intended for estimator development must therefore be recorded for the 60W machine. Do not add 100W observations to the active CSV datasets.

The mixed-machine source datasets that existed before this scope change are preserved unchanged in `archive/2026-12-18/`. They are historical records only and must not be used to train, validate, or calibrate the 60W estimator.

## Production jobs

Whenever feasible, capture:

- original SVG and filename;
- actual measured machine runtime (seconds);
- machine (60W or 100W);
- material and thickness;
- exact LCF profile filename and whether adjusted;
- profile adjustment factor;
- Optim. Vectors: ON/OFF;
- JcT Courbes: ON/OFF;
- geometry metrics from LaserPrep;
- operator notes, unusual interruptions or timing method.

Do not estimate missing metadata after the fact without clearly marking it as an inference. Record the source of each time measurement.

## Controlled tests

Capture the intended variable and all settings that are held constant. Repeat measurements where feasible. Store raw measurements, not only derived rates. Identify replicate runs and avoid mistaking copies or derived values for independent observations.

## Timing convention

Clarify whether time means machine execution time, timer duration, or another definition. Use one definition consistently and record exceptions.

## Material and profile

Material labels should include type and thickness. Profiles should be identified by filename/version and adjustment factor when available.

## Quality flags

Use notes or a future explicit quality field to distinguish verified, provisional, incomplete and suspect observations. Do not delete questionable data without preserving its provenance.

## Additional provenance fields

For each new production observation, record Optim. Vectors and JcT Courbes separately
as ON/OFF/unknown. Record the exact LCF filename, material and thickness, and the
SHA-256 checksum of the exact SVG file when available. Use a shared observation-group
ID when multiple runs use the same source geometry under different settings.

For full-file geometry experiments, create a dedicated record under
`experiments/`. Cross-reference baseline production runs by `job_id`; do not
duplicate them as additional production observations. Record derived-file checksums,
transformation/tolerance, all held-constant settings, and actual machine execution
times. Keep experimental variants out of production-job validation folds unless the
validation design explicitly groups all variants of the same source geometry.


## Repeatable SVG intake (2026-12-17)

Use `intake/production_job_intake_template.csv` for new production observations and
follow `intake/README.md`. Preserve the exact source file in `source_svgs/` where
possible, record its repository-relative path and SHA-256, and run
`python tools/validate_cut_time_datasets.py --intake path/to/intake.csv` before
promoting records to the master ledger.

A production row represents one actual machine execution. Repeated runs of the same
SVG are separate observations and should share an `observation_group_id` once their
geometry relationship is confirmed.

The actual loaded profile (`profile_filename`) must remain distinct from a
catalogue-selected candidate (`profile_candidate_filename`). Record exact versus
rounded-up matching explicitly. Unknown actual settings remain blank; filename
markers are provenance hints, not automatic operator confirmation.

See [DATA_PIPELINE.md](DATA_PIPELINE.md) for the full data flow and the current
audit of which data sources the estimator scripts actually read.
