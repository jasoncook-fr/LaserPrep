# Data Dictionary

## Active dataset scope

The active `production_jobs_master.csv`, `production_job_geometry_features.csv`, and `controlled_tests_master.csv` files contain 60W-machine observations only. The original mixed-machine versions were preserved unchanged under `archive/2026-12-18/` before filtering. Archived 100W observations are historical reference material and are excluded from all 60W estimator training, calibration, and validation.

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


## Versioned derived geometry features (`production_job_geometry_features.csv`)

This table stores geometry extraction results separately from actual machine-run observations.
It permits a job's geometry to be re-extracted with a newer parser without changing its
measured runtime or overwriting earlier feature calculations.

- `job_id`: foreign key to `production_jobs_master.csv`.
- `source_svg_sha256`: checksum of the exact SVG from which features were extracted; must match the linked production row.
- `geometry_fingerprint`: SHA-256 signature of the ordered path list, stroke/fill styles, path data, viewBox and unit scale. It groups byte-different SVG documents when their ordered path geometry and styling are exactly the same; it is not a general topological-equivalence detector.
- `geometry_extraction_version`: parser/tool version or immutable code revision.
- `extracted_at_utc`: extraction timestamp.
- `geometry_source`: final LaserPrep SVG, raw SVG, PDF vector source, etc.
- `svg_path_count`, `total_point_count`, `total_segment_count`: structural geometry features.
- `blue_cut_path_count`, `blue_cut_straight_mm`, `blue_cut_curve_mm`: blue cutting geometry.
- `green_vector_path_count`, `green_vector_mm`: green vector engraving geometry.
- `red_vector_path_count`, `red_vector_mm`: red vector engraving geometry.
- `black_stroke_path_count`, `black_stroke_length_mm`: black stroked geometry, kept distinct from filled area.
- `black_fill_path_count`, `black_fill_area_mm2`: black filled geometry.
- `unclassified_path_count`, `unsupported_path_count`: incomplete or unmapped geometry indicators.
- `transform_detected`, `unit_scale_to_mm`: SVG transform/unit context.
- `geometry_quality_status`: completeness/quality of this extraction.
- `notes`: warnings and extraction caveats.

The logical uniqueness key is (`job_id`, `geometry_extraction_version`). A newer
extraction adds another row; it does not replace the previous version. The same source
SVG may also be associated with multiple actual runs, which remain separate production
ledger rows and may share an observation group.


### Geometry extraction definitions (version 2.2)

The current extractor, `tools/extract_production_job_geometry.py`, uses LaserPrep's
`svg_path_parser.py` and supports absolute and relative `M/L/H/V/C/Z` commands.
Unsupported SVG commands are reported; transforms, clipping and inherited/group
styles are rejected until the extractor can resolve them safely. Inline path
`style` declarations are parsed and take precedence over presentation attributes
for stroke/fill, as required by SVG styling rules.

- `total_point_count`: per subpath, one initial point plus one point for each line
  endpoint or three points for each cubic segment (two control points plus endpoint).
- `total_segment_count`: parsed line and cubic Bézier segment count, including
  explicit closing segments generated by `Z`.
- Blue straight/curve lengths are separated. Green, red and black-stroke lengths
  include both line and cubic segment lengths.
- Cubic lengths use composite Simpson integration with 64 intervals.
- Black fill area is currently an approximation: cubic segments are flattened at
  32 intervals and absolute subpath areas are summed. Compound-path holes are not
  subtracted, so this field must not yet be treated as a precise fill-union area.
- `unit_scale_to_mm` is calculated from the SVG root physical width and viewBox.
  The currently extracted source SVGs in this dataset have a scale of 1.0 because their
  coordinates are already in millimetres.
- `geometry_quality_status=ok` means all path commands were parsed and no SVG
  transforms or clipping were detected; it does not imply that every derived metric
  is exact. `superseded_style_precedence` marks a retained historical extraction
  that is not eligible for model fitting.

The current 60W-only geometry ledger contains 14 feature rows across 9 production
jobs. Five earlier jobs retain both historical extraction version
`laserprep-svg-path-v2.2-relative-mm.1` and corrected version
`laserprep-svg-path-v2.2-relative-mm.2` (10 rows); four additional archive jobs
have a version .2 extraction (4 rows). Version .1 is marked
`superseded_style_precedence` and is not eligible for model fitting. Version .2
applies inline path style precedence when resolving stroke/fill.

The 16-file 60W archive was audited on 2026-12-18. Eleven files were additional
production observations and were added as JOB-0030 through JOB-0040. Four of those
new jobs have version .2 geometry features. Seven remain pending geometry extraction
because the current strict extractor rejects group-level CSS styling. The original
ZIP is referenced in `source_archive`; its SVG bytes are not committed to the
repository. SHA-256 checksums and runtime provenance are recorded. The archive
must be supplied again or the exact SVG files placed under `source_svgs/` before
a fresh checkout can re-extract geometry.

JOB-0033 has the same ordered-path geometry fingerprint as JOB-0016, despite
different SVG bytes and different measured runtimes. The evaluator's geometry
fingerprint grouping therefore keeps these observations together for validation.
JOB-0034 is the 200m05s large black-fill example; its extracted geometry is
described in the 2026-12-18 archive audit.
### Material-source values used during legacy normalization

- `exact_legacy_material_label`: family and thickness were normalized from an exact,
  recognized value in the legacy `material` column. This preserves the recorded
  label; it does not independently verify the physical material.
- `operator_confirmed_material_record`: the material family and thickness were
  recorded in an operator-confirmed production observation.

These provenance values describe the source of the normalized material fields.
They do not establish the actual loaded LCF profile or either manually managed
machine option.

### Optimization-setting provenance values used during legacy normalization

- `user_confirmed_legacy_optimisation_record`: the legacy combined `optimisation` value was explicitly confirmed by the user as an accurate record of both manual toggles. The normalized `optim_vectors` and `jct_curves` values are therefore populated separately for that observation.
- This provenance is distinct from filename markers, catalogue profile settings, and unconfirmed legacy labels. Do not apply it to other rows without equivalent confirmation.


### Geometry extraction version 2.3 — explicit group display value

The extractor now uses `laserprep-svg-path-v2.3-display-inline.1`. This is a
narrow extension of version 2.2: an explicit non-path inline style containing
only `display:inline` is accepted. In SVG, `inline` is the initial display
value, so this declaration does not change visibility or geometry. All other
non-path style declarations remain rejected. Path-level style handling,
transform rejection, clipping rejection and supported path commands are
unchanged. Existing geometry rows are retained; re-extraction appends a new
version rather than replacing earlier calculations.

An audit of the seven pending 60W archive SVGs found exactly one non-path style
declaration in each file: `display:inline` on a group. Their paths have explicit
stroke/fill presentation attributes, no CSS classes or embedded stylesheets,
no transforms or clipping, and use only supported M/L/H/V/C/Z path commands.
They are therefore candidates for extraction with version 2.3, subject to the
normal checksum-verified dry run and review.
