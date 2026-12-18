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
| Machine LCF profiles | `data/cut_time_calibration/lcf_files/60W/` | Sole active profile source; read-only at runtime, versioned in Git. |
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
- `tools/evaluate_runtime_v2.py` now reads `production_jobs_master.csv` and
  `production_job_geometry_features.csv` directly, joining by `job_id` and
  verifying the exact source SVG checksum.
- The evaluator selects one geometry extraction version per run; it does not mix
  parser versions. If coverage ties, it chooses the most recently extracted version. It derives cut length from blue straight + curve length and
  vector length from green + red + black-stroke length.
- Repeated geometry is held out as a group. The evaluator builds connected
  components from both explicit `observation_group_id` values and exact ordered-path
  `geometry_fingerprint` values, so either can join repeated geometry.
- The condition candidate uses confirmed JcT state together with machine identity,
  and only when it has sufficient coverage across distinct geometries. Optim.
  Vectors remains separate run metadata and is not fitted as an independent effect
  until it varies independently in the observations. Filename markers and LCF
  JointCurves/VectorOptimization values are never used to fill blanks.
- It is still research-only. Coefficients are fitted during each evaluation run
  and are not the booking estimator's deployed parameters. LCF Power/Speed are
  catalogued separately and are not yet model inputs.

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
- The extractor uses LaserPrep's `svg_path_parser.py`; relative M/L/H/V/C/Z commands are supported. Unsupported commands are flagged and transforms are rejected rather than silently ignored.
- For final LaserPrep SVGs, calculate mm scale from root width/viewBox. Do not apply the PDF-importer's points-to-mm conversion to final exported SVGs that already use mm coordinates.
- Keep extraction method/version, geometry fingerprint and warnings with derived outputs.
- Re-extraction with a new parser version appends another feature row; it does not overwrite prior derived features or measured runtimes.
- After a new production row (for example JOB-0030) and its source checksum have
been added to the master ledger, run a dry-run first, then append explicitly:
  ```bash
  python tools/extract_production_job_geometry.py --archive /path/to/new_source_archive.zip --job-id JOB-0030
  python tools/extract_production_job_geometry.py --archive /path/to/new_source_archive.zip --job-id JOB-0030 --apply
  ```
  The default extraction version is the current style-aware parser version. For
  archived repository SVGs, omit `--archive` and place the exact files under
  `source_svgs/`. A job/version pair can only be appended once; use a new explicit
  `--geometry-version` when deliberately re-extracting an existing job.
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

## Current geometry coverage

The geometry feature ledger contains 44 feature rows across two extraction
versions for 22 production jobs (JOB-0007 through JOB-0014 and JOB-0016 through
JOB-0029). These were extracted from exact filename-matched SVGs in the supplied
`forAnalysis.zip`, plus the separately uploaded 8m53 SVG used by JOB-0019 through
JOB-0021. Every feature row has a matching SHA-256 in the production ledger.

The ledger retains two extraction versions: 22 historical rows at
`laserprep-svg-path-v2.2-relative-mm.1` and 22 corrected rows at
`laserprep-svg-path-v2.2-relative-mm.2` (44 feature rows total). Version .1 is
marked `superseded_style_precedence`; the evaluator selects .2 by its later
extraction timestamp. Version .2 applies inline SVG style precedence when resolving
stroke/fill, and verifies matching physical scales from both root width and height.

A style audit found one path in several SVGs whose inline style overrode stale
presentation attributes. Version .1 treated it as black fill; version .2 correctly
classifies it as blue cutting geometry. The affected records now have 903 blue cut
paths and no black-filled path for that feature. The older calculations remain in
the ledger for audit but are excluded from model fitting.

The 22 observations form 16 geometry groups:
- JOB-0019, JOB-0020, JOB-0021, JOB-0022, JOB-0026 and JOB-0027 share one exact
  ordered-path geometry fingerprint.
- JOB-0023 and JOB-0025 share a second fingerprint.
- The other 14 observations have distinct fingerprints.

JOB-0001 through JOB-0006 have no source SVGs in the supplied archive. JOB-0015
remains without a feature row because the archived filename does not exactly match
the production ledger filename; it should be linked only after the source identity
is verified. The exact SVG bytes are still not committed to GitHub. Checksums and
archive provenance are recorded, but a fresh checkout cannot re-extract these files
until they are placed under `source_svgs/` or supplied again.

Manual machine settings remain distinct from filename markers. JOB-0019 through
JOB-0021 have confirmed JcT/Optim. Vectors metadata, but all three belong to the
same geometry group. That is insufficient independent geometry coverage for a
condition-effect model, so the evaluator skips that model. Other blank settings
remain unknown. Material family/thickness for JOB-0022 through JOB-0029 remain
filename-derived and unverified; actual loaded LCF profiles remain unknown and
catalogue candidates are not treated as loaded profiles.

## First central-ledger evaluation

The research evaluator was redirected to the two central ledgers and evaluated
22 joined production observations across 16 geometry groups using leave-one-
geometry-group-out validation.

| Candidate | n | MAE | RMSE | Bias |
|---|---:|---:|---:|---:|
| Distance (blue cut + vector length) | 22 | 321.1 s | 411.6 s | +1.4 s |
| Geometry (distance + total segments) | 22 | 305.4 s | 398.6 s | +32.9 s |

The segment-count extension reduces MAE by about 4.9% and RMSE by about 3.2% in
this small cohort, but individual residuals remain large. It also produces a zero-second prediction for JOB-0017 (actual 624 s) after
negative regression output is clamped, which is a clear failure signal. The condition model is skipped because the three confirmed JcT
observations represent only one geometry group. These results are exploratory;
no coefficients are promoted to the booking estimator.

## Non-goals

- This workflow does not automatically alter the current booking estimator.
- It does not turn catalogue LCF candidates into actual machine settings.
- It does not treat filename metadata as operator confirmation except where explicitly confirmed.
- It does not use confounded calibration series as clean physical speed measurements.


## Evaluating the research model from central ledgers

Run the central-dataset evaluator with no external batch-summary or audit CSV:

```bash
python tools/evaluate_runtime_v2.py
```

Optionally pin an extraction version or hold out an entire geometry group by job ID:

```bash
python tools/evaluate_runtime_v2.py --geometry-version laserprep-svg-path-v2.2-relative-mm.1
python tools/evaluate_runtime_v2.py --holdout-job-id JOB-0029
```

The evaluator writes grouped cross-validation predictions, optional holdout
predictions, and a metrics/model JSON under
`experimental_estimation/runtime_v2_central/`. It requires at least five
observations and at least three distinct geometry groups. The condition model is
skipped unless confirmed JcT metadata covers multiple independent geometry groups.
The current eight-row cohort is intentionally exploratory and is not sufficient
to promote coefficients to the production estimator.

## 60W archive intake audit — 2026-12-18

This section is the current dataset-status record and supersedes the older
pre-scope geometry counts and cohort sizes elsewhere in this document.

- Active production ledger: 19 confirmed 60W production observations.
- New archive intake: 11 observations, JOB-0030 through JOB-0040.
- Archive size: 16 SVGs. Five are exact SHA-256 matches to existing production
  observations; the remaining 11 were added as new runs/observations.
- The five existing matches are JOB-0007, JOB-0009, JOB-0016, JOB-0017 and
  JOB-0029. Their existing runtime records were not duplicated.
- Geometry ledger: 14 feature rows across 9 jobs. Four new version .2 rows were
  added for JOB-0033, JOB-0034, JOB-0038 and JOB-0040.
- JOB-0033 has the same ordered-path geometry fingerprint as JOB-0016. These
  are separate measured runs and must be kept together as one geometry group
  during validation.
- Seven new archive files remain without geometry features because the current
  strict extractor rejects their group-level CSS styling. No geometry values
  were guessed or populated for those files.
- All new runtime values are actual machine execution durations confirmed by
  the user from the filenames. Their `runtime_source` is
  `user_confirmed_filename_duration`.
- Filename markers for material and optimization options were not promoted to
  confirmed metadata. Material, actual loaded LCF profile, Optim. Vectors and
  JcT Courbes remain unknown unless independently recorded.
- Source SVG bytes are not committed. The ZIP is retained as an external source
  reference in each new production row, with the SHA-256 of each exact SVG.

### Large black-fill reference: JOB-0034

The 200m05s job is retained as a genuine 60W production observation. Version .2
geometry extraction found 1,204 black-filled paths and approximately 61,545.72
mm2 of summed black-fill area. The black-fill paths span 862.463 x 538.391 mm,
about 87% x 91% of the 990 x 590 mm bed. The overall geometry bounds are
880.920 x 557.255 mm. The fill-area calculation is approximate: it sums
subpath areas and does not subtract compound-path holes. This observation is
kept in the dataset; it is not removed as an outlier.

### Files pending geometry extraction

The following new records remain in the production ledger with
`geometry_source=pending_extraction`:

- `11m25s_60W_OPT_ON.svg`
- `13m33s_60W_CB_1mm_OPT_ON.svg`
- `15m25s_60W_CB-2mm_OPT_OFF.svg`
- `22m24s_60W_CB-2mm_OPT_ON.svg`
- `22m29s_60W_CB-2mm_OPT_ON.svg`
- `26m00s_60W_CB-1.5_OPT_OFF.svg`
- `47m02s_60W_CB-1mm_OPT_ON.svg`

The current extractor's refusal is intentional: it does not resolve inherited
or group-level CSS styles. These files should be revisited only after the parser
can resolve those styles safely. Do not remove the guard or silently reinterpret
the styles to force an extraction.

The 26m00s OPT_OFF file is a separate SVG from existing JOB-0015 (26m00s OPT_ON):
their source hashes differ. Keep both records; do not merge them based on the
shared filename duration.



## 60W group-display style audit — 2026-12-18

The seven pending archive SVGs were inspected individually. Each contains one
group-level `style="display:inline"` declaration; all path elements use explicit
stroke/fill presentation attributes. No CSS classes, embedded stylesheets,
transforms or clipping were found. Every path uses the extractor's supported
absolute/relative M/L/H/V/C/Z commands.

The previous rejection treated every non-path `style` attribute as inherited
CSS, which was unnecessarily broad for these files. The extractor has been
updated narrowly: version `laserprep-svg-path-v2.3-display-inline.1` accepts
only a non-path inline style whose parsed declarations are exactly
`display:inline`. This is the SVG initial display value and does not change
the child paths' geometry. Any other non-path style remains rejected; no
general CSS cascade or inherited paint-style support has been added.

The seven files are now ready for a checksum-verified dry run using version
2.3. Their geometry ledger rows remain pending until that dry run has been
reviewed and explicitly applied. Version 2.2 rows and parser behavior are
unchanged.


## Active estimator machine scope and LCF implementation — 2026-12-18

The active runtime estimator is **60W only**. The 100W machine has been retired from this project. Historical 100W source material may remain in archival commits or mixed historical datasets for provenance, but it must not enter active loaders, profile inventories, training cohorts, model fitting, predictions, reports, or fallbacks.

The sole active LCF directory is `data/cut_time_calibration/lcf_files/60W/`. The estimator reads profiles from this directory rather than maintaining copied settings. Every profile-dependent estimate must retain the exact relative filename and SHA-256 of the bytes read, so later profile edits cannot silently alter the interpretation of earlier estimates.

The fallback for unknown material is the 60W CB_2mm profile:
`data/cut_time_calibration/lcf_files/60W/Carton bois 2mm.lcf`.
The fallback must be explicitly labelled as such, not recorded as confirmed material.

The 60W CB_2mm driver interface confirms eight channel positions: black, red, green, cyan, blue, magenta, yellow, orange. The LCF `Power` and `Speed` values are displayed as percentages after division by 10; PPI is unchanged. See `LCF_PROFILE_MATCHING_RULES.md` for the channel table and interpretation requirements.

A read-only first-stage loader is provided by `booking_estimator/lcf_profiles.py`. It:
- refuses files outside the designated 60W folder;
- requires exactly eight numeric values for `Power`, `Speed`, and `PPI`;
- exposes raw and converted values per channel;
- records the exact source SHA-256;
- provides the CB_2mm fallback loader.

This loader does not yet classify SVG paint or estimate operation runtimes. SVG classification must separately inspect fill and stroke, retain black fill as a distinct workload, and reject unresolved colours or incomplete geometry rather than silently guessing.
