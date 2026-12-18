# Interim source-workbook reconciliation

This directory contains a **read-only, interim reconciliation** of selected machine-cycle observations against the original Excel workbook. It records source cell locations, source formulas, evaluated durations, and the separately maintained normalized correction for N4.

## Files

- `source_reconciliation_interim.csv`: 16 selected comparisons covering:
  - ten exact 50%/100% duration matches in the 60W, 1,600-point series (five compositions for each JcT state);
  - the 100W, JcT ON, 1,600-point pure-line N4 comparison and its 50% counterpart;
  - five 50%/100% comparisons in the 100W, JcT OFF, 800-point series.

## Source identity

The workbook uploaded for this review as `time(3).xlsx` has SHA-256:

`f7a08b4e47f749616b0fac4646812af3c26574d0825b299743a20ec7b35b1c9d`

This matches the source workbook hash already recorded in `dataset_manifest.json` (there named `time(1).xlsx`). The uploaded filename differs, but the file bytes are identical.

## Interpretation and limitations

- The ten 60W/1,600-point equalities are present in the original workbook. The workbook alone does not establish whether the two speed columns represent independent measurements or copied values.
- The original workbook cell `same distance!N4` evaluates to 907 seconds. The normalized dataset retains the separately user-confirmed correction to 1,625 seconds, with `quality_flag=user_confirmed_correction`. The CSV records both values; it does not overwrite either source.
- In the 100W/JcT OFF/800-point series, the 100% setting is shorter for four compositions but 3 seconds longer for the pure-spline composition. This is a descriptive comparison, not a causal conclusion.
- The source workbook is not stored here; the SHA-256 links this record to the workbook already represented by the dataset manifest.
- This is a deliberately narrow interim snapshot, not a complete re-import or reconciliation of the workbook. Additional experimental fields are expected. Re-run the source reconciliation when the completed workbook is supplied.
- Do not use this CSV as estimator input, merge it into the normalized observations, or use it to change model coefficients. It is an audit/documentation artifact only.
- Preserve the original workbook, the normalized observations, and user-confirmed corrections as distinct evidence layers.

## Updating when additional fields arrive

When the completed workbook is available:

1. Verify its SHA-256 and record whether it is a revision of the same workbook or a new source file.
2. Reconcile all populated experimental fields against the existing normalized observations and manifest.
3. Preserve source cell values and formulas, and document corrections separately.
4. Regenerate this interim comparison only if the underlying source values or relevant metadata change; retain a dated prior snapshot if it is superseded.
5. Review the dataset manifest, missing-condition counts, and analysis outputs before considering any modelling work.
