# LaserPrep Runtime Estimator — Technical Handover

**Prepared:** 18 December 2026  
**Resume after:** approximately two weeks  
**Repository:** `jasoncook-fr/LaserPrep`  
**Working branch:** `experiment/runtime-v2-audit`  
**Handover baseline commit:** pending commit for this document; parent is `d1a32660e8fc53f1864ecf3d2710265a0ce4823b`.

This document is the restart point. It records the current technical state, what has been validated, what remains unproven, and the next actions in their recommended order.

---

## 1. Immediate restart instructions

On the Linux workstation, from the existing checkout:

```bash
cd ~/dev/LaserPrep-runtime-v2-audit
git status --short --branch
git log -5 --oneline
```

Check the branch and working tree before changing anything. The expected branch is `experiment/runtime-v2-audit`. Do not switch branches or discard local changes blindly.

If the working tree is clean and the branch is correct:

```bash
git pull --ff-only
```

Then activate the project's existing virtual environment if it is not already active and run the complete test suite:

```bash
python -m pytest booking_estimator/tests tests -q
```

The user reported that the focused tests for the latest fill-area aggregation change passed. The full suite previously passed with 369 tests before that final aggregation change. Therefore, a fresh full-suite run is the first code validation to repeat after resuming.

**Do not run a runtime prediction or alter calibration coefficients as part of this restart.**

---

## 2. Current project objective and scope

LaserPrep prepares student PDF vector files for laser cutting and is being extended with an experimental job-time estimator.

The active estimator work in this branch is restricted to the **60W machine**. The 100W machine has been retired from active estimator processing. Historical mixed-power data may remain in archived source revisions for provenance, but active profile selection, active calibration datasets and future runtime predictions must not mix in 100W data.

The goal of the current stage is to build a trustworthy description of the geometry and laser operations in an SVG, then relate those features to measured **complete machine-cycle time**. This is not yet a validated booking estimator.

A complete machine-cycle time includes laser processing, head travel, machine movements and other overhead. It is not laser-on time or a direct physical cutting speed.

### Non-negotiable modelling rules

- Do not fit or change runtime coefficients until the geometry/operation measurement inputs and calibration evidence have been audited.
- Do not silently guess unresolved paint, CSS, geometry, material, thickness or machine settings.
- Keep stroke length, filled area, segment counts and bounding-box area as distinct quantities.
- Keep controlled calibration observations separate from real-job observations.
- Do not sum separate complete-cycle component times as if they were independent laser-on components; shared overhead can be counted more than once.
- Do not promote exploratory fits or single real-job comparisons into general runtime rules.
- Runtime predictions remain experimental and must not be used to allocate student booking time yet.

---

## 3. Branch and repository state

The branch head immediately before this handover documentation was:

```
d1a32660e8fc53f1864ecf3d2710265a0ce4823b
Aggregate filled-area measurements in descriptive geometry profile
```

Recent relevant commits, newest first:

- `d1a3266` — aggregate filled-area measurements in descriptive geometry profile.
- `95507d8` — set curved fixture tolerances to documented flattening precision.
- `1faad9a` — add controlled SVG fixtures for filled-area validation.
- `63637de` — preserve path parser tests and normalize invalid formula syntax errors.
- `3506a0c` — fix SVG fill-style ambiguity guard syntax.
- `861394c` — mark unresolved SVG styling as unknown for fill measurement.
- `61eb11b` — preserve subpath metadata on transformed SVG arcs.
- `7b9b9c0` — integrate conservative filled-area measurement into SVG geometry analysis.
- `aaa95ea` — correct cubic Bézier area test expectation.
- `e17fa23` — add conservative SVG filled-area measurement.
- `5b02ae0` — document SVG paint metadata integration.
- `e78e66e` — integrate SVG paint resolution into geometry import.
- `612c741` — fix malformed SVG paint test fixtures.
- `3fe997e` — add conservative SVG paint resolver and harden LCF parsing.
- `fcb6dca` — document read-only 60W LCF profile inventory audit.
- `5446ce5` — remove retired 100W LCF profiles from active source folder.

The assistant cannot inspect the user's local working tree or local stashes. Before the break, two unrelated stashes were noted and must be preserved:

- `stash@{0}`: temporary config retention change on `feature/calibration-analysis`.
- `stash@{1}`: backup LaserPrep work before returning to main on `feature/complex-geometry-topology`.

Do not drop, apply, or otherwise alter those stashes as part of this estimator work. Do not create another branch or worktree unless explicitly agreed.

---

## 4. What is implemented now

### 4.1 Geometry measurement

The experimental `booking_estimator` pipeline can:

- Read SVG root physical dimensions and viewBox.
- Apply viewport normalization and element/group affine transforms.
- Convert supported SVG primitives and paths to normalized millimetre geometry.
- Parse line, quadratic Bézier, cubic Bézier and elliptical arc path segments.
- Measure segment and element lengths.
- Report segment type counts, topology/connectivity indicators and geometry bounds.
- Report coverage warnings for unsupported or unmeasured drawable elements.
- Build an aggregated descriptive geometry profile and workload feature bundle.

Supported drawable geometry includes `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon` and `path`. It is not a full SVG renderer. Coverage warnings must be taken seriously.

### 4.2 SVG paint resolution and import integration

`booking_estimator/svg_paint.py` resolves stroke and fill separately and is integrated at the SVG geometry-import boundary.

It supports inherited presentation attributes, inline style declarations, common named colours, 3/6-digit hex, integer/percentage RGB, `none`, visibility, opacity, fill-opacity, stroke-opacity and the seven laser palette colours plus orange.

The imported `VectorPath` records retain independent stroke/fill statuses, raw paint, channel, diagnostics and effective opacity. Invisible paths resolved by the paint resolver are skipped.

This is deliberately conservative, not a complete CSS/SVG renderer. Stylesheet selectors, class-based CSS, `!important`, gradients, patterns, masks, filters, `currentColor`, context paint and `<use>` shadow-tree styling are not fully resolved. Where those constructs affect paint, the resolver reports unresolved paint rather than guessing.

Documentation: `booking_estimator/SVG_PAINT_RESOLVER.md`.

### 4.3 Filled-area measurement

`booking_estimator/fill_measurement.py` implements conservative filled-area measurement from normalized-mm segments.

Supported segments: line, quadratic Bézier, cubic Bézier, elliptical arc and transformed arc. Curves are flattened to a tolerance; the default area flattening tolerance is 0.01 mm. Fill implicitly closes open subpaths, and both `nonzero` and `evenodd` fill rules are supported for compound contours, nested holes and disjoint rings.

Self-intersecting contours and intersecting compound contours return unresolved rather than a guessed area.

The area measurement is integrated into `analyze_svg_geometry()`. Each measured element may report:

- `fill_area_status`
- `fill_area_mm2`
- `fill_rule`
- `fill_ring_count`
- `fill_area_diagnostic`

SVG default fill, inherited fill and fill-rule are considered. Explicit `fill=none` and zero fill opacity are not applicable. If a stylesheet or class-based styling is detected, the fill-area result is unresolved because the analyzer cannot safely infer the effective fill.

### 4.4 Aggregated profile

The latest commit `d1a3266` aggregates per-element fill measurements in `geometry_profile.py`:

- `fill_area_status_counts`
- `measured_fill_element_count`
- `total_measured_fill_area_mm2`
- `not_applicable_fill_element_count`
- `unresolved_fill_element_count`
- `fill_area_measurement_complete`

The profile version is 2 and workload feature version is 2. Fill area is kept separate from path length and bounding-box area.

**Important:** fill area is currently descriptive geometry only. It is not yet used by `runtime_model.py` and does not change runtime predictions.

---

## 5. Latest real-SVG test — 18 December 2026

The user supplied:

```
7m26s_60W_CB-2mm_OPT_OFF(1).svg
```

The SVG was analyzed locally by the user with `analyze_svg_geometry()` and `build_workload_features()`.

Structural inspection before the run found:

- Physical page 1000 × 600 mm, matching viewBox.
- 42 path elements.
- 28 black-filled paths, all using `fill-rule="evenodd"`.
- 14 paths with no fill.
- 9 blue-stroked paths and 5 green-stroked paths.
- No CSS classes, stylesheet or element transforms detected.

Reported analyzer output:

| Measurement | Result |
|---|---:|
| Coverage | complete |
| Warnings | 0 |
| Measured elements | 42 |
| Total segments | 7,492 |
| Total path length | 1,565.391 mm |
| Measured filled paths | 28 |
| Not-applicable/no-fill paths | 14 |
| Unresolved fill paths | 0 |
| Total measured fill area | 1,294.554342 mm² |
| Fill measurement complete | true |

This is a successful end-to-end software run for this particular SVG: all 42 paths were measured, 28 filled paths received an area result, and 14 unfilled paths were excluded without warnings.

### Important unresolved numerical validation

One path dominates the total:

- `path12`: 1,041.6572315 mm², 223.036 mm length and 4,546 segments.
- It represents approximately 80.5% of the reported total filled area and about 60.7% of all segments.

The next task is an independent geometric cross-check, starting with `path12`. Confirm that the area is plausible for the actual shape and that the compound contour/hole interpretation is correct.

Also note that the aggregate is the sum of per-path areas. If separate filled paths overlap, the same physical region may be counted more than once. Therefore, 1,294.554 mm² is **not necessarily the unique visible filled area of the whole drawing**. Do not call it unique material area without a separate overlap/union analysis.

The SVG itself has not been committed to the repository as a test fixture. It was supplied in the conversation. Preserve the source file locally if it is to be used for future repeatability; do not assume the attachment will be available after the break.

No code, calibration data or runtime coefficients were changed as a result of this real-SVG run.

---

## 6. Test status

The user reported:

- Full test suite previously passed: **369 tests**.
- Controlled filled-area validation fixtures passed.
- Focused tests for the latest aggregation commit passed:
  `booking_estimator/tests/test_geometry_profile.py` and `booking_estimator/tests/test_workload_features.py`.

Because the latest aggregation commit was made after the earlier 369-test run, rerun the full suite after resuming:

```bash
python -m pytest booking_estimator/tests tests -q
```

Do not claim the full suite has passed against the latest commit until that command has been run locally and the output shared.

---

## 7. Machine-cycle data and calibration status

The active controlled machine-cycle dataset is 60W-only and lives under `data/machine_cycle_calibration/`.

Key files:

- `machine_cycle_observations.csv.gz`: 98 measured 60W observations.
- `missing_conditions.csv.gz`: 34 planned but missing 60W observations.
- `material_color_speed_profiles.csv.gz`: 96 profile rows.
- `dataset_manifest.json`: source hash, machine filter, counts and provisional status.
- `real_job_observations.csv`: separate real-job observations, not controlled calibration data.
- `test_pdf/`: six controlled vector PDFs and a results template.

The dataset is provisional. The full source workbook was `time-v2(1).xlsx`, SHA-256 `d4e2d993a3acd466966630a8b4f4b45a97e86710b907facf6b28473ceb961115`. The archived mixed-power source revision retains 100W provenance, but active estimator data must remain 60W-only.

The machine-cycle analysis is descriptive. No new coefficients have been promoted to the production runtime model.

### LCF profile source

Active profile directory:

```
data/cut_time_calibration/lcf_files/60W/
```

There are 21 inspected 60W LCF profiles. They contain eight values for each of the Power, Speed, PPI, EngraveFlag and CutFlag arrays. The active loader is read-only, strict and preserves source-file SHA-256 provenance.

Unknown material fallback is the 60W `Carton bois 2mm.lcf` (CB_2mm) profile and must be labelled `fallback_unknown_material`, not represented as a confirmed material match.

If exact thickness is unavailable, the documented rule is to select the next available thickness above the requested thickness within the same material family and record that rounding. If no same-family profile exists, report unresolved profile match; do not silently select a different family.

The CB_2mm driver interface screenshot confirmed channel order:
1 black, 2 red, 3 green, 4 cyan, 5 blue, 6 magenta, 7 yellow, 8 orange.

For CB_2mm, Power and Speed LCF values correspond to displayed percentages divided by 10; PPI is unchanged. This conversion is verified against the CB_2mm screenshot only. Check at least one other profile in the driver UI later before treating the mapping as universal.

`JointCurves` and `VectorOptimization` are manually managed run settings and must not be inferred from LCF files.

See `data/cut_time_calibration/LCF_60W_PROFILE_AUDIT_2026-12-18.md` and `data/cut_time_calibration/LCF_PROFILE_MATCHING_RULES.md`.

---

## 8. Controlled point/segment PDFs — still required

The six controlled PDFs remain useful and have **not** been superseded by the new geometry analysis.

They answer a different question:

- SVG analysis measures what geometry a job contains.
- Machine runs measure how the actual machine processes that geometry and how it affects complete-cycle time.

The PDF set isolates line/curve composition and geometry density while keeping nominal total path length at 20,000 mm.

| File family | Geometry | Segments | Nominal length |
|---|---|---:|---:|
| `lines_800points_400segments_20m.pdf` | straight lines | 400 | 20,000 mm |
| `curves_800points_400segments_20m.pdf` | cubic Bézier | 400 | 20,000 mm |
| `mixed_800points_400segments_20m.pdf` | 50% lines / 50% curves | 400 | 20,000 mm |
| `lines_1600points_800segments_20m.pdf` | straight lines | 800 | 20,000 mm |
| `curves_1600points_800segments_20m.pdf` | cubic Bézier | 800 | 20,000 mm |
| `mixed_1600points_800segments_20m.pdf` | 50% lines / 50% curves | 800 | 20,000 mm |

The PDF files use blue vector strokes, no fill, 0.1 mm stroke width and compact page boxes. The filenames' “points” values are nominal; record the actual counts reported by the laser software because PDF import may alter node counts.

The first-pass plan in `test_pdf/README.md` is intentionally small. Do **not** automatically run the full 24-run matrix. Begin with the 400-segment straight-line PDF at the two specified speed settings, with two repetitions at each setting, and review those results before expanding to curves and mixed geometry.

A previously reported real-job cycle time or the recent filled-SVG test is not a substitute for these controlled geometry-density runs.

Results template:
`data/machine_cycle_calibration/test_pdf/results_template.csv`

Record actual software-reported dimensions, point/node count, segment count and path length. Keep material, thickness, placement, orientation, focus, power, JcT, optimization and all other settings unchanged; vary only the planned speed condition. Time the complete machine cycle with consistent start/end events and record interruptions.

---

## 9. Real-job observations already recorded

The corrected CB-1.5 OPT reruns were documented in commit `7261f7c` and appended to `real_job_observations.csv`:

- `52m52s_60W_CB-1.5_OPT_OFF.svg` — 52:52.
- `25m22s_60W_CB-1.5_OPT_ON.svg` — 25:22.

They have matching path-data geometry, but the embedded layer label says CB 1mm while the filenames say CB-1.5; thickness was therefore left unresolved. The OPT_ON file also has stale embedded document-name metadata. These are one real-job pair, not a controlled optimization experiment. Do not infer a general optimization factor from them.

The earlier incorrectly named 26-minute observations were superseded and must not be used.

---

## 10. Recommended next steps after the break

Work through these in order. Do not skip ahead to runtime fitting.

### Step 1 — Re-establish repository and test state

1. Check branch, working tree and recent commits.
2. Pull fast-forward only if clean and on the expected branch.
3. Run the full test suite.
4. If anything fails, stop and fix that before continuing.

### Step 2 — Independently validate the real-SVG filled-area result

1. Obtain the exact source SVG again if it is not retained locally.
2. Isolate `path12` and independently calculate or inspect its filled region.
3. Check its `evenodd` compound contours and ring/hole structure.
4. Cross-check a few smaller filled paths too.
5. Establish whether paths overlap; distinguish sum of per-path areas from unique union area.
6. Record the validation method, tolerance and results in a small test/audit note.

Do not change the area algorithm merely because a value looks large. First compare against an independent geometric reference and understand the path structure.

### Step 3 — Validate paint and operation metadata on real geometry

The recent real SVG has 9 blue-stroked paths, 5 green-stroked paths and 28 black-filled paths. Review whether the imported path metadata assigns these independently and correctly. Do not assume colour alone proves machine operation until compared with the laser software's operation assignment.

Stylesheet/class-based styling, unsupported paint and ambiguous cases must remain unresolved rather than guessed.

### Step 4 — Run the small controlled machine PDF experiment

Use the first-pass protocol in `test_pdf/README.md`:

- 400 straight segments, nominal 20 m.
- Two speed conditions.
- Two repeats per condition.
- Keep all other conditions fixed.
- Record complete-cycle time and actual laser-software geometry counts.

Review the first results before authorizing more runs. Then decide whether to test curves and mixed geometry.

### Step 5 — Continue controlled geometry experiments

If the first comparison is clean and useful, extend to the 400-segment curve/mixed PDFs and later the 800-segment files. Do not treat the combined doubling of points and segments as an isolated point-count effect.

### Step 6 — Reconcile model features and calibration evidence

Only after the geometry and machine tests are validated:

- Define operation-specific path-length and filled-area features.
- Decide how overlapping fills should be represented.
- Preserve LCF profile path and checksum in each relevant observation/estimate.
- Confirm the LCF channel mapping against another profile.
- Decide how complete-cycle overhead and interactions should be modelled.
- Validate on held-out real jobs and report uncertainty/error, not just fit quality.

No coefficient-fitting or production model promotion is authorized by the current state.

---

## 11. Known limitations and audit questions

1. **Filled-area accuracy:** the current real-SVG result has not yet been independently cross-checked.
2. **Overlapping fills:** summing per-element areas can double-count overlap.
3. **CSS coverage:** stylesheet and class-based styling are conservatively unresolved; the analyzer is not a full browser-grade SVG renderer.
4. **SVG references and effects:** `<use>`, clipping, masks, filters and some advanced paint features are not fully evaluated by the geometry analyzer.
5. **Compound geometry:** self-intersections and intersecting compound contours are unresolved by design.
6. **Arc/curve approximation:** filled-area measurement uses flattening tolerance; numerical accuracy must be checked against representative shapes.
7. **Paint-to-operation semantics:** channel colour and imported metadata do not alone prove the laser software's actual operation assignment.
8. **LCF mapping:** the driver conversion/order is screenshot-verified for CB_2mm only.
9. **Calibration sample size:** the machine-cycle workbook has 98 measured 60W observations and 34 missing conditions; many conditions have no repeats.
10. **Real-job data quality:** some metadata (material thickness, driver settings, optimization state) is absent or conflicting.
11. **Runtime model:** current model remains unvalidated and fill area is not used by it.

---

## 12. Useful file map

| Purpose | Repository location |
|---|---|
| This handover | `docs/RUNTIME_ESTIMATOR_HANDOVER_2026-12-18.md` |
| Experimental estimator overview | `EXPERIMENTAL_ESTIMATOR.md` |
| Estimator package overview | `booking_estimator/README.md` |
| SVG paint resolver status | `booking_estimator/SVG_PAINT_RESOLVER.md` |
| Paint resolver implementation | `booking_estimator/svg_paint.py` |
| SVG geometry import | `svg_geometry_import.py` |
| Geometry measurement | `booking_estimator/geometry_measurement.py` |
| Filled-area algorithm | `booking_estimator/fill_measurement.py` |
| Aggregated geometry profile | `booking_estimator/geometry_profile.py` |
| Workload feature bundle | `booking_estimator/workload_features.py` |
| Runtime model (unchanged/unvalidated) | `booking_estimator/runtime_model.py` |
| LCF loader | `booking_estimator/lcf_profiles.py` |
| LCF inventory audit | `data/cut_time_calibration/LCF_60W_PROFILE_AUDIT_2026-12-18.md` |
| LCF matching rules | `data/cut_time_calibration/LCF_PROFILE_MATCHING_RULES.md` |
| Machine-cycle dataset guide | `data/machine_cycle_calibration/README.md` |
| Controlled PDF plan and instructions | `data/machine_cycle_calibration/test_pdf/README.md` |
| Controlled PDF results template | `data/machine_cycle_calibration/test_pdf/results_template.csv` |
| Real-job observations | `data/machine_cycle_calibration/real_job_observations.csv` |

---

## 13. End-of-session status

**Safe stopping point:** the latest focused tests passed, a real SVG completed geometry and fill-area analysis with complete coverage and zero warnings, and no calibration/runtime coefficients were changed.

**Next action on return:** verify the local branch and run the full test suite. Then independently validate `path12` and the real-SVG filled-area total before changing or extending the implementation.

Do not treat the current filled-area total as independently validated, and do not treat the runtime estimator as ready for bookings.
