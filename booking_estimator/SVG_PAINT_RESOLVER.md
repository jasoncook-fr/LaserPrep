# SVG Paint Resolver — Research Stage

**Status:** integrated at the SVG geometry-import boundary for source paint metadata; not used by runtime predictions or calibration.

## Purpose

`booking_estimator` must eventually distinguish the paint operations that an SVG requests. Stroke and fill are resolved independently; an element can therefore contribute to both operation classes. This is necessary to keep black stroke workload distinct from black filled-area workload.

## Current implementation

`svg_paint.py` exposes `resolve_svg_path_paints(source)`. It returns one `PathPaint` record per SVG `path` element, including:

- raw stroke and fill values;
- parsed RGB values and mapped laser channel, where supported;
- separate status for each paint (`mapped`, `near`, `none`, `unsupported`, or `unresolved`);
- effective visibility and cumulative group/path opacity;
- diagnostics for unsupported style constructs.

It currently supports:
- inherited SVG presentation attributes;
- inline `style` declarations, which override presentation attributes;
- `none`, common named colours, 3/6-digit hex, and integer/percentage `rgb(...)`;
- inherited `visibility`, `fill-opacity`, and `stroke-opacity`;
- cumulative ancestor `opacity` and ancestor `display:none`;
- all seven colours in the general palette plus the driver's orange channel.

## Deliberate limitations

This is a conservative first pass, not a complete CSS/SVG renderer. It does not evaluate stylesheet selectors, class-based rules, `!important`, gradients, patterns, masks, filters, `currentColor`, context paint, or `<use>` shadow-tree styling. Where those constructs may affect paint, the resolver reports unresolved paint rather than guessing.

The resolver is now called by `svg_geometry_import.py`. Its results are attached independently to each imported `VectorPath` as stroke/fill status, raw paint, channel, diagnostics, and effective opacity. The importer uses confidently mapped paint colours for its existing geometry colour fields and skips paths resolved as invisible. The existing fill filtering and clipping logic remain in place.

This integration does not calculate filled area, derive stroke length by paint operation, or make paint metadata part of runtime predictions. In particular, a fill is not yet a runtime feature: its geometric area must be calculated and validated before the estimator can use it.

## LCF loader hardening

`booking_estimator/lcf_profiles.py` now requires the single expected `[iLASER-4000]` section, rejects duplicate sections/keys and key/value lines outside a section, and continues to validate the three eight-value arrays. The inspected 60W profiles use this section name. Raw-file SHA-256 provenance is unchanged.

## Validation boundary

The new tests exercise the resolver and section-aware LCF loader. The resolver and importer integration have focused tests. Passing them validates these functions and metadata propagation only. It does not establish end-to-end SVG coverage, area accuracy, channel timing, or runtime-estimator accuracy. Runtime coefficients and predictions remain unchanged.
