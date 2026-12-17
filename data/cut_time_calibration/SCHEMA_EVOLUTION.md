# Schema Evolution

The CSV schema is evolving as the experiment grows.

## Rules

- Prefer additive fields to renaming/removing existing fields.
- Preserve legacy columns so earlier observations remain readable.
- Document units and definitions in the data dictionary.
- Do not change a field's meaning without versioning or migration notes.
- Normalize new experimental dimensions only when the definitions are clear.
- Consider a separate schema version/quality status field in future revisions.

## Planned improvements

1. [Completed 2026-12-17] Add independent `optim_vectors` and `jct_curves` columns for new production records; retain the legacy `optimisation` field.
2. Explicitly record laser speed setting (percentage) for controlled tests.
3. Record profile power/speed values and profile revision where relevant.
4. Clarify fill engraving direction, scan strategy, and other fill settings.
5. Add a data-quality flag and timing-method field.
6. Archive source spreadsheet and raw files with the normalized data.

Changes should be reviewed against existing records before applying a migration.

## 2026-12-17 additive migration

Added the following columns to the end of `production_jobs_master.csv`:
`optim_vectors`, `jct_curves`, `observation_group_id`, `source_svg_sha256`,
`measurement_method`, and `quality_status`. Existing rows and legacy columns are
preserved; unknown historical values remain blank. Full-file SVG experiments now have
a separate archive under `experiments/`, with baseline production rows referenced by
stable job IDs.


## Legacy CSV integrity repair (2026-12-17)

During the additive migration, a structural audit found pre-existing rows whose
unquoted commas or surplus empty cells caused values to spill across CSV columns.
The production ledger was normalized to a consistent 29-column shape:

- JOB-0014 and JOB-0015: commas inside the operator notes are now correctly quoted.
- JOB-0016 and JOB-0017: legacy material labels and geometry fields were realigned
  to their documented columns; unknown profile-adjustment and speed-factor values
  remain blank. JOB-0017's original geometry note was retained and the repair is
  disclosed in its operator notes.

No measured runtime was changed. The original observation values and explanatory
notes were retained. All production-ledger rows now have the same number of columns.


## 2026-12-17 same-geometry optimization experiment

Added experiment `SAME-GEOMETRY-OPT-001` under `experiments/`. Two non-byte-identical
SVG documents were directly compared: their 96 ordered path elements, path data,
path attributes and styling match; document/viewport metadata differs. The operator
confirmed both machine runs used the same 60W Carton bois 1mm LCF profile and that
power, speed and PPI were unchanged. Optim. Vectors was ON for the 298-second run
and OFF for the 1,072-second run.

Both observations share `geometry_group_id=SAME-GEOMETRY-OPT-001`. Group-aware
validation must hold them out together; do not allow one run into training while
the other is tested. This is a dedicated controlled comparison, not a universal
optimization coefficient and not two independent geometries.


## 2026-12-17 production SVG intake expansion

Extended `production_jobs_master.csv` additively from 29 to 41 columns. The original
29 columns and all existing observations are preserved. Added:

- `source_svg_path`, `source_archive`
- `geometry_source`, `runtime_source`
- `material_family`, `material_thickness_mm`
- `profile_candidate_filename`, `profile_match_type`,
  `profile_candidate_thickness_mm`, `profile_match_source`
- `optim_vectors_source`, `jct_curves_source`

The actual loaded profile remains in the legacy `profile_filename` field. Candidate
profile matches are separate and must never be represented as proof of the profile
actually loaded. The source path is blank when the exact SVG is not archived in this
repository; a checksum can still identify the externally supplied source.

Added a reusable intake template at `intake/production_job_intake_template.csv`,
source-asset conventions at `source_svgs/README.md`, and the non-mutating validator
`tools/validate_cut_time_datasets.py`. The validator checks identifiers, machine and
runtime fields, checksums, profile-thickness consistency and source-file integrity.
Legacy rows lacking newer provenance fields are retained and reported as warnings.

Eight user-confirmed runtime observations were appended as JOB-0022 through JOB-0029.
Their actual runtimes and source SVG checksums are recorded. Geometry has since been
extracted for these jobs and for additional earlier production records. Actual loaded
LCF profiles and unconfirmed manual settings remain unknown; candidate LCF profiles
are catalogue matches only. The original source ZIP has not been committed, so the
checksums do not imply the SVG bytes are available in a fresh repository checkout.


The production ledger was further extended with `machine_source` and `material_source`
so machine identity and material/thickness provenance can be recorded independently.
The eight new observations have user-confirmed machine identity from the filename
convention, but filename-derived material metadata remains unverified.


Added `tools/append_production_runtime_observations.py` as a dry-run-first append
utility. It validates incoming records, assigns the next available JOB ID, rejects
reused IDs and exact duplicate intake rows, and requires explicit `--apply` before
modifying the master ledger. The original ledger remains append-only by workflow.


## 2026-12-17 separate versioned geometry feature ledger

Created `production_job_geometry_features.csv` as a derived-data table keyed by
`job_id` and `geometry_extraction_version`. It stores path/point/segment counts,
operation-specific lengths and areas, unsupported/unclassified geometry counts,
transform/unit context, source checksum, extraction provenance and quality status.

Geometry extraction is now kept separate from actual runtime observations. Re-running
a parser creates a new feature row rather than overwriting the production job's
measured runtime or erasing the previous extraction. The dataset validator checks
foreign keys, source checksums, duplicate job/version pairs and numeric feature values.


## 2026-12-17 geometry fingerprint and central evaluator

Extended `production_job_geometry_features.csv` with additive
`geometry_fingerprint`. This is a SHA-256 signature of the ordered SVG path data,
stroke/fill styling, viewBox and unit scale. It allows byte-different SVG documents
with exactly matching ordered path geometry to share a validation group, without
claiming general topological equivalence.

Populated 22 versioned geometry rows for JOB-0007 through JOB-0014 and JOB-0016
through JOB-0029 using `laserprep-svg-path-v2.2-relative-mm.1`. The extraction
parser now supports relative M/L/H/V/C/Z commands and explicitly rejects unsupported
commands and transforms.
The geometry ledger remains separate from measured runtime records.

Updated `tools/evaluate_runtime_v2.py` to join the production and geometry ledgers
directly by job ID and checksum. The research evaluator no longer requires external
batch-summary or audit CSVs. It selects a single extraction version, groups repeated
geometry, and includes manual condition effects only when their values are confirmed
and sufficiently represented. This is a research-only data-path change; no production
estimator coefficients were modified.


The geometry feature ledger now contains 44 rows across two extraction versions for
22 production jobs: JOB-0007 through JOB-0014 and JOB-0016 through JOB-0029. Exact
source SVG checksums were added to the production ledger for previously un-hashed
rows, with archive provenance recorded. JOB-0001 through JOB-0006 and JOB-0015
remain without versioned geometry features because the matching source assets are
unavailable or not yet linked with verified identity.


## 2026-12-17 inline SVG style precedence correction

A source audit found paths whose inline `style` declarations overrode stale
presentation attributes. The first extraction version had read the presentation
attributes directly, misclassifying one blue cut path as black fill in the affected
SVGs. The corrected extractor now resolves inline path `stroke` and `fill`
declarations before classification and includes those effective values in the
geometry fingerprint. It also checks that physical width and height scales agree.

Added a second 22-row feature set at
`laserprep-svg-path-v2.2-relative-mm.2`. The original .1 rows are retained but
marked `superseded_style_precedence`, so the evaluator excludes them. The .2
version is the active full-coverage dataset. This correction changes blue cut path
counts/lengths and removes the spurious black-fill area for the affected jobs; it
does not change measured runtimes or production observations.
