# Controlled 20 m SVG geometry tests

These six files are **new test geometries**, not reconstructions of the missing original workbook SVG.

## Test matrix

| File stem | Geometry | Segments | Nominal endpoint count | Total path length |
|---|---|---:|---:|---:|
| lines_800points_400segments_20m | straight lines | 400 | 800 | 20,000 mm |
| curves_800points_400segments_20m | cubic Bézier curves | 400 | 800 | 20,000 mm |
| mixed_800points_400segments_20m | 200 lines + 200 cubic curves | 400 | 800 | 20,000 mm |
| lines_1600points_800segments_20m | straight lines | 800 | 1,600 | 20,000 mm |
| curves_1600points_800segments_20m | cubic Bézier curves | 800 | 1,600 | 20,000 mm |
| mixed_1600points_800segments_20m | 400 lines + 400 cubic curves | 800 | 1,600 | 20,000 mm |

The “points” in filenames means two endpoints per segment for a nominal comparison. Cubic Bézier segments also have two control handles; the laser software may count nodes/points differently. **Use segment count and geometry type as the reliable definitions**, and record any counts reported by the machine software.

## Construction

- SVG physical units are millimetres.
- Each file contains separate, non-overlapping subpaths laid out on a grid.
- Every segment has the same target path length within its file.
- Line segments are exact. Cubic Bézier segment lengths were numerically calibrated to the same target length; total length is nominally 20,000 mm.
- Mixed files alternate line and curve segments.
- Stroke-only black vector paths; no fills, text, transforms, or raster content.
- These files intentionally use many independent subpaths. This introduces path-start / travel overhead, so results describe these test files and are not direct replicas of the earlier workbook experiment.

## Before cutting

1. Open each SVG in the machine software and verify physical dimensions are in millimetres and the drawing fits the intended usable bed area.
2. Confirm curves remain cubic curves after import (not unexpectedly flattened or simplified).
3. Check the software's reported path length, node/point count, segment count and job preview. Record what it reports; do not assume filename counts match software terminology.
4. Use the same suitable test material, thickness, placement, orientation, focus, power, JcT, optimization and all other machine settings throughout. Change only nominal speed between speed conditions.
5. Follow the machine's normal operating and material-safety procedures. Supervise every run.

## Suggested first pass

Do not start with all 24 runs. First check one file at low-risk settings and confirm import and dimensions. Then run the **400-segment line file** at 50% and 100% speed, twice per setting, keeping all other settings unchanged. If that works and results are useful, continue with the other five files.

The test is intended to separate geometry composition (lines vs curves vs mixed), geometry density (400 vs 800 segments), nominal speed (50% vs 100%), and repeatability (two runs per condition).

A complete matrix is 6 files × 2 speeds × 2 repetitions = 24 runs. It is acceptable to stop after the first controlled comparison and review results before proceeding.

## Recording results

Use `results_template.csv`. Record actual software-reported counts and path length, not just filename assumptions. Time the **complete machine cycle** consistently, from the same start event to the same end event for every run. Record interruptions or unusual machine behaviour in notes.

No calibration data or estimator coefficients are changed by these files.
