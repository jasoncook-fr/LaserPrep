# Runtime Estimator Data Pipeline

Last reviewed: 2026-12-17  
Scope: experimental runtime calibration on `experiment/runtime-v2-audit`.

## Purpose

This document defines where runtime evidence lives, how it enters the repository, and how it may be used to improve estimator formulas. New observations must be appendable without overwriting earlier evidence or silently changing estimator behaviour.

The repository distinguishes:

1. **Source evidence** — original SVGs, machine profiles, operator/machine runtime records and source workbooks.
2. **Normalized observations** — structured ledgers that preserve one row per actual machine run or controlled test.
3. **Derived measurements** — geometry extraction, profile matching, feature tables and diagnostics.
4. **Calibration and validation** — reproducible model fitting and held-out evaluation.
5. **Estimator parameters** — explicitly versioned parameters promoted only after review.

Do not mix these layers or overwrite measured observations with derived values.

## Authoritative data locations

| Data | Repository location | Meaning |
|---|---|---|
| Real machine runs | `data/cut_time_calibration/production_jobs_master.csv` | One row per actual production execution. Repeated runs of identical geometry remain separate rows. |
| Derived SVG geometry | `data/cut_time_calibration/production_job_geometry_features.csv` | One row per job and geometry-extraction version. Re-extractions remain separate from measured runtime records. |
| Controlled tests | `data/cut_time_calibration/controlled_tests_master.csv` | Deliberately designed tests; retain their test group and quality caveats. |
| Original SVG assets | `data/cut_time_calibration/source_svgs/` | Exact SVG files used for geometry extraction or machine execution. Preserve the file bytes. |
| Machine LCF profiles | `data/cut_time_calibration/lcf_files/{60W,100W}/` | Versioned profile source files. |
| Profile matching rules | `data/cut_time_calibration/LCF_PROFILE_MATCHING_RULES.md` | Same-machine/material matching, round thickness upward, use Power/Speed only, and keep actual loaded profile distinct from a catalogue candidate. |
| Workbook-derived cycle tests | `data/machine_cycle_calibration/` | Controlled machine-cycle observations and related diagnostics. This is a separate evidence stream. |
| Experimental model results | `data/cut_time_calibration/experimental_estimation/` and `data/machine_cycle_calibration/` | Derived outputs; never substitute for source observations. |

## What currently informs the estimator code

This is an implementation audit, not a recommendation to trust every current coefficient.

### `integrated_time_estimator.py`

- Reads `controlled_tests_master.csv` for the filled-engraving regression.
- Its `cut_rate()` also reads the controlled ledger, but currently selects the historical **bad-distance** series. That series is documented as confounded and must not be treated as a sound distance-scaling calibration.
- Defines a path to `production_jobs_master.csv`, but the current script does not read it.
- Uses a manually supplied provisional vector-engraving rate and overhead.

### `estimate_svg_job.py`

- Imports `fill_model()` and `cut_rate()` from `integrated_time_estimator.py`.
- Therefore inherits the controlled-test limitations above.
- Uses a provisional vector rate and a rough SVG geometry parser; it is not a validated complete-cycle model.

### `estimate_svg_cut_time.py`

- Uses hard-coded cut, vector and fill coefficients.
- Does not load either normalized ledger or LCF profiles.
- Its SVG parser has documented limitations around transforms, units, fill topology and unsupported path commands.

### Runtime v2 research candidate

- `booking_estimator/runtime_v2_candidate.py` is a research-only regression module.
- `tools/evaluate_runtime_v2.py` currently receives a batch runtime summary and an audit CSV as command-line inputs. It does not load the production or controlled-test master ledgers itself.
- It is marked not for production. Its coefficients are fitted during the evaluation run and are not the booking estimator's deployed parameters.

### Other archived data

- `machine_cycle_observations.csv.gz` and related workbook-derived files are not currently read by the scripts above.
- LCF files are catalogued source evidence, but the scripts above do not yet load their Power/Speed values as model inputs.
- `production_jobs_master.csv` is the intended central ledger for real runs, but it is not yet wired into the production estimator's calibration path.

**Consequence:** adding observations to the ledgers improves the research evidence base immediately, but it does not automatically alter the current estimator. A separate, reproducible calibration step must explicitly consume the chosen data and produce a reviewed model.

## Adding new SVG cutting observations

Follow this workflow for every new batch.

### 1. Preserve the source SVG

- Keep the exact final SVG that was actually sent to the machine whenever available.
- Place repository copies in `data/cut_time_calibration/source_svgs/`.
- Do not silently simplify, flatten, recolour, repair or otherwise modify the archived source.
- If a modified variant is tested, archive it as a separate file and record its relationship to the original.
- Record its SHA-256 checksum in the production ledger. The checksum identifies the exact bytes used.
- If the SVG cannot be committed, retain its checksum and document the external archive/location; do not pretend the source asset is in Git.

### 2. Record one row per machine execution

Start from `intake/production_job_intake_template.csv`. A separate machine run is a separate observation, even if the SVG is identical to another run.

Required before a row is promoted to the master ledger:
- unique job ID (the append tool can assign it);
- source SVG filename and SHA-256;
- machine and source of machine metadata;
- actual elapsed machine runtime in seconds and its source;
- measurement method and quality status;
- explicit provenance for material, settings and geometry, including `unknown` or `pending` where necessary.

Do not calculate runtime from the filename. A filename duration may be used only when the operator confirms it represents the actual runtime. Record that confirmation in `runtime_source` and notes.

Machine and material metadata have separate provenance fields. A confirmed machine identity does not automatically confirm the material or thickness parsed from the same filename.

### 3. Record settings and profiles without conflating them

- `optim_vectors` and `jct_curves` are separate manual machine settings.
- Record each setting only when confirmed; otherwise leave it blank.
- Record the source of each setting in its corresponding `*_source` field.
- Do not infer the actual loaded LCF profile from the material/thickness in the filename.
- `profile_filename` is the profile actually loaded, only when known.
- `profile_candidate_filename` is a catalogue candidate selected under the documented matching rules; it is not evidence that the operator loaded it.
- If no exact LCF thickness exists, use the next available thickness above the requested thickness within the same machine and material family. Record `rounded_up`; never silently round down or switch machine/material family.
- Only LCF `Power` and `Speed` are relevant to this analysis. Do not treat LCF JointCurves or VectorOptimization values as actual operator settings.

### 4. Extract and version geometry

- Prefer the exact final LaserPrep SVG used for the run.
- Record `geometry_source` as `final_laserprep_svg`, `raw_svg`, `pdf_vector`, or another explicit source.
- Store extracted features in `production_job_geometry_features.csv`, keyed by `job_id`, exact SVG checksum and `geometry_extraction_version`.
- Do not overwrite the actual runtime ledger when geometry extraction is improved. A new parser version creates a new feature row for the same job.
- Keep extraction method/version and warnings with derived outputs.
- Do not put approximate/raw-SVG measurements into fields that imply final LaserPrep geometry.
- Keep cut length, vector engraving length, filled area, path/segment counts and other features distinct by operation.
- Geometry extraction can be repeated as the parser improves; retain each version so its effect on model performance can be evaluated.

### 5. Group related observations

- Use `observation_group_id` for repeated runs of the same geometry or controlled variants.
- Same SVG hash is strong evidence of identical source bytes, but a different hash does not necessarily mean different geometry.
- Flattened, transformed or otherwise modified SVGs should remain separate source assets. Assign a shared group only after geometry equivalence has been checked.
- Never count repeated runs of one geometry as independent geometries during validation. Keep the runs as separate runtime observations.

### 6. Validate and append

Run:

```bash
python tools/validate_cut_time_datasets.py
python tools/validate_cut_time_datasets.py --intake path/to/intake.csv
python tools/append_production_runtime_observations.py path/to/intake.csv
```

The append tool is dry-run by default. Review the proposed IDs and records, then use `--apply` to write the append:

```bash
python tools/append_production_runtime_observations.py path/to/intake.csv --apply
```

The tool checks the intake against the master schema, requires runtime and provenance fields, assigns the next unused `JOB-####` IDs when blank, rejects reused IDs and exact duplicate intake rows, and appends without replacing earlier observations. Resolve errors before applying. Never recycle IDs or replace measured times with estimates.

The default validator checks the production ledger, controlled-test ledger and geometry feature ledger. It verifies geometry foreign keys and checksums, duplicate job/version pairs, and non-negative numeric feature values. Use `--skip-geometry` or `--skip-controlled` only when intentionally validating a subset.

## How new observations may improve formulas

1. Re-run geometry extraction and diagnostics against the enlarged source ledger; write versioned outputs to the geometry feature ledger.
2. Reconcile duplicates and group related geometries before splitting training and validation sets.
3. Separate controlled tests from real production jobs. They answer different questions and should not be pooled blindly.
4. Keep complete machine-cycle runtime distinct from laser-on time or isolated operation time.
5. Evaluate candidate features and formulas using geometry-grouped holdouts. Avoid validating on another run of geometry already used for fitting.
6. Report sample size, condition coverage, missing metadata, MAE/RMSE/bias and individual large errors.
7. Save predictions, residuals, model parameters, training-data identifiers and source commit together.
8. Promote a model only after review. Never update production coefficients automatically when a new row is added.

## Current eight added observations

Eight user-confirmed machine runtimes have been appended as JOB-0022 through JOB-0029 in the production ledger. Their actual runtimes and source SVG checksums are recorded. Machine identity is confirmed from the filename convention; material family and thickness remain filename-derived and unverified. Geometry remains pending. Actual loaded LCF profiles and the two manual settings remain unconfirmed; candidate LCF matches are explicitly marked as catalogue candidates only.

The uploaded `forAnalysis.zip` itself has not yet been committed as an archive. The checksums identify the eight supplied SVG files, but geometry extraction must wait until the source files are available in the repository or supplied again.

## Non-goals

- This workflow does not automatically alter the current booking estimator.
- It does not turn catalogue LCF candidates into actual machine settings.
- It does not treat filename metadata as operator confirmation except where explicitly confirmed.
- It does not use confounded calibration series as clean physical speed measurements.
