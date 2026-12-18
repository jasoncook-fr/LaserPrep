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
