# SVG Paint Resolver — Research Stage

**Status:** isolated research utility; not connected to PDF import, production processing, or runtime predictions.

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

It does not parse path geometry, calculate path length, count segments, calculate filled area, resolve clipping, or apply transforms. Those remain separate tasks. In particular, a fill is not yet a runtime feature: its geometric area must be calculated and validated before the estimator can use it.

## LCF loader hardening

`booking_estimator/lcf_profiles.py` now requires the single expected `[iLASER-4000]` section, rejects duplicate sections/keys and key/value lines outside a section, and continues to validate the three eight-value arrays. The inspected 60W profiles use this section name. Raw-file SHA-256 provenance is unchanged.

## Validation boundary

The new tests exercise the resolver and section-aware LCF loader. Passing those tests validates these isolated functions only. It does not establish end-to-end SVG coverage, area accuracy, channel timing, or runtime-estimator accuracy. The production pipeline and all runtime coefficients remain unchanged.
