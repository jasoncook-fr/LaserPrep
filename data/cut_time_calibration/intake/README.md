# Production SVG observation intake

Use `production_job_intake_template.csv` for each new batch of real machine runs.

## Procedure

1. Copy the template to a new file, for example `intake_2027-01-15.csv`.
2. Add one row per actual machine execution. If the same SVG is run twice, add two rows.
3. Preserve the exact source SVG in `../source_svgs/` when possible. Put its repository-relative path in `source_svg_path` and calculate SHA-256 from the exact file bytes.
4. Enter the actual machine runtime in seconds. Do not parse or trust the filename duration unless the operator confirms it.
5. Leave unknown fields blank. Never fill unknown settings with defaults.
6. Keep `profile_filename` for the profile actually loaded. Use `profile_candidate_filename` only for a catalogue match under `../LCF_PROFILE_MATCHING_RULES.md`.
7. Record Optim. Vectors and JcT Courbes independently, and identify the source of each value.
8. Run `python tools/validate_cut_time_datasets.py --intake path/to/intake.csv`.
9. Review the dry-run output from `python tools/append_production_runtime_observations.py path/to/intake.csv`. If correct, append with `--apply`; the tool assigns unused JOB IDs automatically and preserves existing observations.

The template is intentionally permissive: it can hold incomplete intake records while geometry, runtime or settings are being confirmed. The master ledger is stricter. Only observations with a confirmed actual runtime should be promoted as production runtime records.

## Provenance rules

- `runtime_source=user_confirmed_filename_duration` means the operator explicitly confirmed the filename duration as the actual machine runtime.
- `runtime_source=machine_log` means the duration came from a machine-generated record.
- `runtime_source=operator_timer` means an operator measured the elapsed run.
- `optim_vectors_source` and `jct_curves_source` should state how the individual settings were confirmed; blank settings should have source `unknown` or remain blank.
- `profile_match_source=repository_catalog_candidate_only` means a candidate was selected from the repository's LCF inventory, not that it was loaded.
- `geometry_source=pending_extraction` is appropriate until the exact SVG has been analysed.

See [DATA_PIPELINE.md](../DATA_PIPELINE.md) for the full data flow and estimator-source audit.
