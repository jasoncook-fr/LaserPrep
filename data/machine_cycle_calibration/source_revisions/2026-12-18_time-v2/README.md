# Machine-cycle workbook re-import — 2026-12-18

This directory contains a clean re-import of the latest supplied workbook, `time-v2(1).xlsx`, plus explicit 60W-only derivatives.

## Source identity and comparison

- Latest workbook SHA-256: `d4e2d993a3acd466966630a8b4f4b45a97e86710b907facf6b28473ceb961115`
- Previous workbook SHA-256: `f7a08b4e47f749616b0fac4646812af3c26574d0825b299743a20ec7b35b1c9d`
- Exactly four cells changed, all newly populated measured durations on the `same distance` sheet: N18 = 592 s, N19 = 564 s, N20 = 536 s, and T42 = 1,855 s.
- No other cell differences were found across the three sheets.
- The previous user-confirmed correction at `same distance!N4` (907 s in source, normalized as 1,625 s) is retained.

## Files

Mixed-machine re-import:
- `machine_cycle_observations.csv`: 195 measured observations (97 × 100W, 98 × 60W).
- `missing_conditions.csv`: 69 unmeasured conditions (35 × 100W, 34 × 60W).
- `material_color_speed_profiles.csv`: 192 profile rows (96 × 100W, 96 × 60W).

60W-only derivative:
- `machine_cycle_observations_60w.csv`: 98 measured observations.
- `missing_conditions_60w.csv`: 34 unmeasured conditions.
- `material_color_speed_profiles_60w.csv`: 96 profile rows.

## Interpretation

- All 60W files are filtered explicitly with `machine_power_w == 60`.
- Every duration is a complete machine-cycle duration, including laser processing, head travel, machine movements and other overhead. It is not laser-on time.
- Blank or formula-error duration cells remain in the missing-condition table, not zero.
- Same-distance tests are the primary controlled geometry series. Bad-distance tests remain flagged `confounded_distance`.
- Filled engraving JcT is unspecified and remains blank. The material/color profile table retains JcT as stated by its headers (100W ON, 60W OFF); this does not establish JcT for separate fill tests.
- Material/color profile speed values are percentages, as confirmed by the experimenter.
- The dataset remains provisional and is not merged into production runtime coefficients.

## Promotion status

This is a versioned re-import snapshot. Existing top-level machine-cycle snapshots and manifest were deliberately not overwritten because the local worktree has uncommitted edits to those files. After reconciling those edits, this snapshot can be promoted to the active dataset in a separate controlled step.
