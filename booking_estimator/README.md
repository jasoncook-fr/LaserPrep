# Booking Estimator (experimental)

An isolated experimental package for SVG analysis and future laser-runtime prediction.

## Current scope

- **Stage 1:** root SVG physical-dimension parsing and viewBox scale resolution.
- **Stage 2:** geometry records, points, bounding boxes, affine matrix composition, and SVG transform-list parsing.
- **Stage 3:** primitive extraction, group transforms, and inherited styles.
- **Stage 4:** SVG path data parsing for absolute and relative M/L/H/V/Z, cubic Bézier C/S, and quadratic Bézier Q/T commands, including smooth-control reflection, and elliptical arc A/a commands.

Path parsing produces line, cubic, quadratic Bézier, and elliptical arc segment records in SVG user coordinates. Length measurement is implemented for all four segment types. Geometry bounds, millimetre normalization, and laser-operation classification remain future work.

The geometry foundation deliberately keeps extraction, normalization, measurement, and classification separate. Transform-list parsing currently supports matrix, translate, scale, rotate (including a center), skewX, and skewY. Coordinates in future geometry analysis are intended to be normalized to millimetres.

Absolute SVG units are converted using the CSS SVG reference of 96 px per inch. Unitless root dimensions are treated as CSS px. If either physical root dimension is absent, physical dimensions are deliberately not inferred from the viewBox alone. Aspect-ratio mismatches are flagged; full SVG preserveAspectRatio behavior is not yet implemented.

## Development

Run tests from the repository root:

```bash
python -m pytest -q booking_estimator/tests
```


## Segment length measurement (Stage 8, partial)

The `lengths` module measures line segments exactly and quadratic/cubic Bézier curves and elliptical arcs numerically using adaptive Simpson integration of parametric speed. SVG elliptical arcs are converted from endpoint form to center/angular form, including radii correction. `path_length()` sums supported segments. Results remain in the coordinate units of the parsed segments (conversion to millimetres comes later).


## Geometry transformation pipeline (Stage 9.1)

The `geometry_pipeline` module provides affine vector transformation, matrix determinant and inverse, and transformed line, quadratic, and cubic Bézier records. Elliptical arcs are preserved in an explicit transformed-arc wrapper rather than rewritten into potentially incorrect ellipse parameters under arbitrary affine transforms. SVG hierarchy integration and millimetre normalization remain subsequent stages.



## SVG hierarchy transform integration (Stage 9.2)

The `svg_transform_integration` module exposes `extract_transformed_paths()`.
It extracts SVG path records and applies the composed transforms inherited from
nested groups and path elements to line and Bézier segments. Arc records are
retained as explicit transformed-arc wrappers. Styles and source IDs remain
available. Primitive conversion, root viewport/viewBox normalization, and
millimetre conversion are still separate stages.


## SVG viewport normalization (Stage 9.3)

The `viewport` module maps SVG viewBox coordinates into physical viewport millimetres and implements `preserveAspectRatio`: `none`, all nine alignment positions, and `meet`/`slice` (including the default xMidYMid meet and optional defer token). This mapping is an explicit matrix; integration into full geometry processing and unit conversion follows in Stage 9.4.


## Physical path normalization (Stage 9.4)

The `svg_normalization` module provides `normalize_svg_paths()`, requiring physical root dimensions and mapping extracted path geometry to millimetre coordinates using the root viewBox/preserveAspectRatio mapping and element/group transforms. It returns source/style metadata and explicitly labels the output coordinate unit as mm. Primitive shape conversion and full transformed-arc length treatment remain pending.


## Unified geometry analysis (Stage 9.5, initial implementation)

The `geometry_measurement` module exposes `analyze_svg_geometry()`, converting supported paths and SVG primitives into normalized millimetre segment geometry and reporting per-element plus total lengths. Primitive conversion supports rect (including rounded rects), circle, ellipse, line, polyline and polygon. Elliptical arcs are measured numerically, including arcs transformed by arbitrary affine matrices, using adaptive Simpson integration of transformed parametric speed. Output retains IDs, source element/type and styles, and includes a warning list for elements that fail processing. This remains an experimental geometric perimeter/line-length analysis, not yet laser runtime prediction or operation classification.


## Geometry validation and coverage (Stage 9.6, initial)

The unified analyzer now excludes elements and groups marked `display:none` or hidden/collapsed visibility, avoids measuring geometry inside SVG definitions (`defs`, `symbol`, clipping paths, masks), and reports explicit coverage warnings for unmeasured text, images, references (`use`), foreign objects, and unsupported drawable tags. These warnings are intended to prevent partial geometry results from being mistaken for complete file analysis. SVG unit-bearing primitive attributes and broader reference/definition resolution remain future work.


### Stage 9.6 follow-up — absolute units in primitive attributes

Primitive geometry length attributes now accept supported absolute SVG units (mm, cm, in, pt, pc, px), converting them to equivalent CSS px user units before the viewport normalization pipeline. Unitless values remain in the document's user-coordinate system. Percentages and font-relative units are not handled and produce explicit extraction errors. This does not apply unit suffixes to path-data coordinates or point lists.


### Stage 9.6 — explicit coverage classification

The analyzer returns `coverage_complete`, `coverage_status` (complete/partial), `warning_count`, `warning_element_types`, and `measured_element_count`. Any coverage/extraction warning currently makes the result partial, rather than implying that the reported total includes all relevant SVG geometry. A positive measurement tolerance is required. This is a conservative initial classification; it is not yet a full SVG semantic audit.


### Stage 9.7 — coverage scan hardening

The coverage scan skips XML comments and known structural, styling, animation, gradient, filter, and other non-drawing SVG nodes. Unknown SVG element names remain conservative warnings. Duplicate warning entries are removed by element ID/type/message signature. This improves warning signal quality but is not a complete SVG renderer or a guarantee that all visible/cut geometry is accounted for.


### Geometry profile — segment statistics

The geometry analyzer now reports segment counts per measured element and aggregated counts for line, quadratic Bézier, cubic Bézier, arc, transformed arc, and other segment types. Counts are descriptive geometric features only and do not imply laser operation classification or runtime.


### Geometry profile — topology/connectivity metrics

Each measured element now includes conservative segment-chain topology metrics in normalized millimetres: continuity, closed/open status, gap count, estimated subpath count, and first/last chain endpoints. Discontinuities are evaluated between consecutive extracted segments using the analysis tolerance. These are chain-level estimates, not a full SVG path topology reconstruction (e.g. they do not distinguish explicit moveto commands if segment endpoints happen to connect).


### Geometry profile — bounding boxes and spatial extent

Measured elements now expose axis-aligned bounds in normalized millimetres (min/max coordinates, width, height and bounding-box area), with document-level aggregate bounds across measured geometry. Bézier bounds use their control points (conservative bounds rather than tight curve extrema). Elliptical arcs are sampled for bounds, including transformed arcs; arc bounds are approximate and sample-based. Bounding-box area is a spatial footprint feature, not actual filled area or material consumption.


### Stage 10 — aggregated geometry profile

`geometry_profile.build_geometry_profile()` converts measurement output into a higher-level descriptive workload profile: total and categorized segment length, element and segment counts, closed/open element counts, short-segment indicators, average segment/element lengths, and average element/document bounding-box characteristics. It propagates coverage status. These features are descriptive only; no laser-operation classification or runtime model is implied. The short-segment threshold is configurable (default 1 mm).


### Stage 11 — geometric complexity indicators

The `geometry_complexity` module analyzes connected consecutive-segment transitions and reports turning-angle distribution, mean/median/maximum and accumulated angle, configurable sharp-turn counts, and a turn-density indicator per metre. Transitions across gaps larger than tolerance are excluded. Arc endpoint tangent estimates are sample-based. These metrics describe geometric direction changes only and are not machine-motion or runtime predictions.


## Stages 12–18 — feature and calibration groundwork

- Stage 12: `spatial_complexity` provides a coarse grid density and distribution profile. Element bounding-box centroids assign each element to a grid cell; this is a proxy, not exact spatial path rasterization.
- Stages 13–14: `operation_features` accepts explicit style-to-operation mappings only. It does not infer cutting or engraving from colors without a caller mapping. `workload_features` combines existing and new features.
- Stage 15: `machine_model` supplies configurable machine parameters. Default configurations are placeholders and must not be treated as measured speeds.
- Stage 16: `calibration` creates and stores JSON Lines records with actual runtime, file identifiers, machine/material context and optional feature/configuration snapshots.
- Stage 17: `runtime_model` offers a transparent geometry-length baseline using assumed effective speeds and optional simple corner penalty. It is **unvalidated** and not suitable for operational scheduling.
- Stage 18: `validation` computes error metrics for paired predicted/actual runtime observations.

### Example

```python
from booking_estimator.geometry_measurement import analyze_svg_geometry
from booking_estimator.workload_features import build_workload_features
from booking_estimator.machine_model import MachineConfig
from booking_estimator.runtime_model import estimate_runtime

measurement = analyze_svg_geometry(svg_text)
features = build_workload_features(measurement)
config = MachineConfig("machine-id", 60, 10, source="placeholder")
result = estimate_runtime(features, config, material="plywood", thickness_mm=3)
# result confidence is deliberately marked unvalidated
```

These additions are experimental feature/calibration scaffolding. The baseline prediction is not trained, machine settings are not verified, and the spatial grid is coarse. Actual calibration records and independent validation are required before runtime predictions are used for bookings or machine planning.


## Provisional complete-machine-cycle calibration data

The `machine_cycle_calibration` module reads the normalized controlled-test dataset in `data/machine_cycle_calibration/`. Its observations are full machine-cycle durations (laser processing, head travel, machine movements and overhead), not laser-on times. It provides condition summaries and descriptive fill-area fits only. The confounded `bad_distance` series are excluded from default summaries; incomplete conditions remain separate from measured observations. Material/colour profile speed units are intentionally left unknown.

This calibration layer is not connected to `runtime_model.estimate_runtime()` and does not change any production estimator coefficients. The component tests are separate complete cycles, so their times must not be added together as though they were independent laser-on components: that could count shared overhead multiple times. Promotion to a whole-job model requires additional experiment design, metadata confirmation, repeats and validation against production jobs.

To regenerate the normalized data from a later workbook, see `data/machine_cycle_calibration/README.md`.


## 60W LCF profile source and channel loader

The active estimator supports the 60W machine only. The designated profile source is
`data/cut_time_calibration/lcf_files/60W/`; no 100W profile is selectable by the
active estimator. Unknown material falls back to the 60W
`Carton bois 2mm.lcf` (CB_2mm) profile and must be labelled as a fallback.

`lcf_profiles.py` is a read-only first-stage loader. It validates the eight
`Power`, `Speed`, and `PPI` channel values, returns both raw and interpreted
settings, and records the exact source file SHA-256. The 60W driver channel order
is black, red, green, cyan, blue, magenta, yellow, orange. Displayed Power and
Speed percentages are the LCF values divided by 10; PPI is unchanged.

This is profile loading only. SVG colour/fill/stroke classification and runtime
integration remain subsequent stages. See
`data/cut_time_calibration/LCF_PROFILE_MATCHING_RULES.md`.

## Filled-area measurement and aggregation

`fill_measurement.measure_filled_area()` measures geometric fill area from
segments normalized to millimetres. It is integrated into
`analyze_svg_geometry()` and aggregated by
`geometry_profile.build_geometry_profile()`. It remains separate from stroke
path length, segment statistics and bounding-box area.

The implementation supports line, quadratic Bézier, cubic Bézier, elliptical
arc and transformed-arc segments. Curves are flattened to a configurable
tolerance (default 0.01 mm). SVG implicit fill closure is applied. Compound
contours support `nonzero` and `evenodd` fill rules, including nested holes
and disjoint contours.

Each measured element reports `fill_area_status`, `fill_area_mm2`,
`fill_rule`, `fill_ring_count` and an optional diagnostic. The aggregated
geometry profile reports status counts, measured element count, total measured
fill area, not-applicable/unresolved counts and a completeness flag.

This is a conservative geometry measurement, not a full SVG renderer.
Self-intersecting contours and intersecting compound contours remain
unresolved. Stylesheets and class-based styling make fill measurement
unresolved rather than guessed. Clipping, masks and advanced SVG paint/effect
semantics are not fully evaluated. Summing per-element areas may double-count
overlapping filled paths; it is not necessarily the unique visible filled
area of the drawing.

**Filled area is not currently used by the runtime model.** It does not imply
laser operation classification, engraving time or a validated booking
estimate. Independent numerical validation on representative real SVGs is
still required.

For current status, limitations and the next work sequence, see
[`docs/RUNTIME_ESTIMATOR_HANDOVER_2026-12-18.md`](../docs/RUNTIME_ESTIMATOR_HANDOVER_2026-12-18.md).
