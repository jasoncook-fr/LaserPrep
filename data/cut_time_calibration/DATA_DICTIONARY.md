# Data Dictionary

## Production jobs (`production_jobs_master.csv`)

- `job_id`: stable ID (`JOB-####`).
- `date`: date the job was measured, where known.
- `svg_filename`: source SVG filename.
- `machine`: 60W or 100W.
- `actual_time_seconds`: observed runtime in seconds.
- `notes`: job-specific notes.
- `path_count`, `blue_cut_paths`, `green_engrave_paths`, `red_engrave_paths`, `black_fill_paths`: existing geometry/path counts, if captured.
- `optimisation`: legacy combined note; future records should separate the two optimization toggles.
- `profile_filename`: machine profile used, if known.
- `profile_adjusted`: whether a modified profile was used, if known.
- `speed_factor`: profile adjustment factor, if known.
- `material`: material and thickness, if known.
- `blue_cut_straight_mm`, `blue_cut_curves_mm`, `green_vector_mm`, `red_vector_mm`: measured geometry lengths in mm.
- `black_fill_area_mm2`: filled area in square mm.
- `repeat_number`: repeat/replicate identifier, if relevant.
- `operator_notes`: additional context.

Legacy fields are retained. Where possible, future rows should capture Optim. Vectors and JcT Courbes as separate explicit fields; the existing combined `optimisation` field is not a substitute for those fields.

## Controlled tests (`controlled_tests_master.csv`)

- `record_id`: stable ID (`CAL-####`).
- `source`: original source filename or reference.
- `test_group`: experiment grouping.
- `machine`: 60W or 100W.
- `optimization`: setting or experimental condition as transcribed; currently often JcT ON/OFF or scan direction. This column is historical and not a fully normalized pair of machine toggles.
- `measurement_type`: what was measured.
- `geometry`: shape, dimensions, distance or line/spline composition as described in source.
- `actual_time_seconds`: measured duration in seconds.
- `measurement_units`: time unit, generally seconds.
- `derived_rate`: optional calculated rate; blank where not recalculated.
- `notes`: provenance, interpretation limitations and caveats.

The controlled CSV is a transcription/normalization of the colleague's measurements. Do not interpret unknown details as known facts.

## Added production-job fields (2026-12-17)

The following additive columns extend `production_jobs_master.csv`:

- `optim_vectors`: Optim. Vectors setting, normalized as ON/OFF; blank means unknown.
- `jct_curves`: JcT Courbes / Joint Curves setting, normalized as ON/OFF; blank means unknown.
- `observation_group_id`: groups measurements of the same source geometry or related
  controlled condition. Rows in one group are not independent geometries for validation.
- `source_svg_sha256`: SHA-256 checksum of the exact source SVG analyzed/run.
- `measurement_method`: timing basis; use `actual_machine_execution` for elapsed
  time while the machine executes the job.
- `quality_status`: provenance status such as `operator_confirmed`; this does not
  imply independent third-party verification.

The legacy `optimisation` field is retained for compatibility. New rows should populate
both explicit toggle columns and may also retain a readable legacy summary.

## Controlled SVG experiment archive

Full-file SVG experiments are stored separately under `experiments/`. The experiment
CSV records source/variant filenames and checksums, flattening tolerance, exact profile,
machine settings, actual runtime and any related production job ID. Baseline runs that
already exist in the production ledger are cross-referenced by job ID rather than
re-created as new production rows. Derived SVG variants are experiment observations,
not independent production jobs.


## Production ledger provenance and intake fields (2026-12-17)

The production ledger has additive fields to support repeatable SVG ingestion:

- `source_svg_path`: repository-relative path to the exact archived SVG; blank means the file is not archived in this repository.
- `source_archive`: external/source archive reference when relevant.
- `geometry_source`: provenance of extracted geometry, e.g. `final_laserprep_svg`, `raw_svg`, `pdf_vector`, or `pending_extraction`.
- `runtime_source`: provenance of actual runtime, e.g. `machine_log`, `operator_timer`, or `user_confirmed_filename_duration`.
- `material_family` and `material_thickness_mm`: normalized material identity and requested thickness.
- `profile_candidate_filename`: catalogue candidate selected under the LCF matching rules. This is not proof of the profile actually loaded.
- `profile_match_type`: `exact`, `rounded_up`, `unresolved`, or `unknown`.
- `profile_candidate_thickness_mm`: thickness of the candidate LCF profile.
- `profile_match_source`: provenance of the candidate match, e.g. `repository_catalog_candidate_only`.
- `optim_vectors_source` and `jct_curves_source`: provenance of each separately recorded manual setting.

The existing `profile_filename` remains reserved for the **actual loaded profile**, only when known. Do not copy the candidate filename into this field.

For new records, leave unknown settings and actual loaded profile blank. Filename markers may be retained in notes, but must not be silently promoted to confirmed operator settings.

The intake template is `intake/production_job_intake_template.csv`. The validator is `tools/validate_cut_time_datasets.py`. See [DATA_PIPELINE.md](DATA_PIPELINE.md) and [intake/README.md](intake/README.md).


- `machine_source`: provenance of machine identity, e.g. operator confirmation, machine log, or filename-only inference.
- `material_source`: provenance of material family/thickness, e.g. operator confirmation, machine log, or filename-only inference.

Do not assume that machine and material metadata have the same confidence. A confirmed runtime on the machine named in a filename can establish the machine while material/thickness remain filename-derived and unverified.
