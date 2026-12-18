# Controlled 20 m vector PDF geometry tests

These six files are newly generated controlled test geometries, not reconstructions of the missing original workbook drawings.

## Test matrix

| File | Geometry | Segments | Nominal endpoints | Nominal path length |
|---|---|---:|---:|---:|
| `lines_800points_400segments_20m.pdf` | straight lines | 400 | 800 | 20,000 mm |
| `curves_800points_400segments_20m.pdf` | cubic Bézier curves | 400 | 800 | 20,000 mm |
| `mixed_800points_400segments_20m.pdf` | 50% lines / 50% cubic Bézier curves | 400 | 800 | 20,000 mm |
| `lines_1600points_800segments_20m.pdf` | straight lines | 800 | 1600 | 20,000 mm |
| `curves_1600points_800segments_20m.pdf` | cubic Bézier curves | 800 | 1600 | 20,000 mm |
| `mixed_1600points_800segments_20m.pdf` | 50% lines / 50% cubic Bézier curves | 800 | 1600 | 20,000 mm |

## File properties

- Native PDF vector paths: straight segments use PDF line operators; curves use cubic Bézier operators. No raster content.
- Stroke color: pure blue RGB (0, 0, 1); no fill.
- Stroke width: 0.1 mm.
- Each segment is a separate subpath.
- Compact PDF page dimensions:
  - `lines_800points_400segments_20m.pdf`: 268.0 × 169.0 mm
  - `curves_800points_400segments_20m.pdf`: 281.0 × 259.1 mm
  - `mixed_800points_400segments_20m.pdf`: 268.0 × 303.1 mm
  - `lines_1600points_800segments_20m.pdf`: 278.0 × 169.0 mm
  - `curves_1600points_800segments_20m.pdf`: 189.0 × 249.1 mm
  - `mixed_1600points_800segments_20m.pdf`: 278.0 × 223.1 mm
- Total path length is nominally 20,000 mm per file. Each segment is 50 mm in the 400-segment files and 25 mm in the 800-segment files. Cubic Bézier control points are calibrated to those arc lengths.
- Mixed files contain equal numbers of straight and curved segments, arranged in separate compact panels.

## Import checks before cutting

1. Open a PDF in the laser software and verify it imports as vector geometry, not a raster image.
2. Confirm blue is assigned to the machine's vector-cut operation. Do not cut if it is assigned to fill/engraving or another unexpected operation.
3. Check physical dimensions, path length, reported point/node count, segment count and preview. PDF import may alter reported node counts.
4. Confirm curves remain vector curves or are converted into a sufficiently faithful vector approximation.
5. Check the drawing fits the usable bed and no paths overlap.
6. Keep material, thickness, placement, orientation, focus, power, JcT, optimization and all other settings unchanged; vary only speed.
7. Follow normal machine and material-safety procedures. Supervise every run.

## Suggested first pass

Do not start with all 24 runs. First inspect the 400-segment line PDF at low-risk settings and verify import and operation assignment. Only then run it at 50% and 100% speed, twice per setting, keeping all other settings unchanged. Review those results before expanding the test.

A complete matrix is 6 files × 2 speeds × 2 repetitions = 24 runs. It is acceptable to stop after the first controlled comparison.

## Recording results

Use `results_template.csv`. Record actual software-reported dimensions, counts and path length. Time the complete machine cycle consistently, using the same start and end events for every run. Record interruptions or unusual machine behaviour.

No calibration data or estimator coefficients are changed by these files.
