"""Conservative SVG filled-area measurement in normalized millimetres.

This module measures geometric fill area only. It does not infer laser runtime.
Curves are flattened to a documented tolerance. Self-intersecting or
intersecting compound rings are reported as unresolved rather than guessed.
"""
from __future__ import annotations

import math

from .geometry import Point
from .lengths import _arc_parameters


def _distance(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _point_line_distance(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length == 0:
        return _distance(point, start)
    return abs(dy * point[0] - dx * point[1] + end[0] * start[1] - end[1] * start[0]) / length


def _flatten_bezier(points, tolerance, depth=0):
    start, end = points[0], points[-1]
    flatness = max(_point_line_distance(p, start, end) for p in points[1:-1])
    if flatness <= tolerance or depth >= 18:
        return [start, end]
    levels = [list(points)]
    while len(levels[-1]) > 1:
        previous = levels[-1]
        levels.append([((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                       for a, b in zip(previous, previous[1:])])
    left = [level[0] for level in levels]
    right = [level[-1] for level in reversed(levels)]
    return (_flatten_bezier(left, tolerance, depth + 1)[:-1]
            + _flatten_bezier(right, tolerance, depth + 1))


def _arc_polyline(segment, tolerance):
    params = _arc_parameters(segment)
    if params is None:
        return [tuple(segment["start"]), tuple(segment["end"])]
    rx, ry, theta1, delta = params
    x1, y1 = segment["start"]
    x2, y2 = segment["end"]
    phi = math.radians(float(segment["rotation"]))
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = xp*xp/(rx*rx) + yp*yp/(ry*ry)
    factor = math.sqrt(max(0.0, (rx*rx*ry*ry-rx*rx*yp*yp-ry*ry*xp*xp) /
                            (rx*rx*yp*yp+ry*ry*xp*xp))) if lam <= 1 else 0.0
    if int(segment["large_arc"]) == int(segment["sweep"]):
        factor = -factor
    cxp, cyp = factor*rx*yp/ry, factor*-ry*xp/rx
    cx = cp*cxp - sp*cyp + (x1+x2)/2
    cy = sp*cxp + cp*cyp + (y1+y2)/2
    radius = max(rx, ry)
    if tolerance >= radius:
        max_angle = math.pi / 4
    else:
        max_angle = 2 * math.acos(max(-1.0, min(1.0, 1 - tolerance/radius)))
        max_angle = max(max_angle, math.radians(0.25))
    count = max(1, math.ceil(abs(delta) / max_angle))
    return [(cx + cp*rx*math.cos(theta1+delta*i/count) - sp*ry*math.sin(theta1+delta*i/count),
             cy + sp*rx*math.cos(theta1+delta*i/count) + cp*ry*math.sin(theta1+delta*i/count))
            for i in range(count + 1)]


def _flatten_segment(segment, tolerance):
    kind = segment.get("type")
    if kind == "line":
        return [tuple(segment["start"]), tuple(segment["end"])]
    if kind == "quadratic":
        return _flatten_bezier([segment["start"], segment["control"], segment["end"]], tolerance)
    if kind == "cubic":
        return _flatten_bezier([segment["start"], segment["control1"],
                                segment["control2"], segment["end"]], tolerance)
    if kind == "arc":
        return _arc_polyline(segment, tolerance)
    if kind == "transformed_arc":
        points = _arc_polyline(segment["segment"], tolerance)
        matrix = segment["matrix"]
        return [(p.x, p.y) for p in (matrix.apply(Point(*xy)) for xy in points)]
    raise ValueError(f"Unsupported fill segment type: {kind!r}")


def _split_subpaths(segments, tolerance):
    rings = []
    current = []
    current_subpath = None
    for segment in segments:
        points = _flatten_segment(segment, tolerance)
        subpath = segment.get("subpath_index")
        if current and subpath is not None and current_subpath is not None and subpath != current_subpath:
            if len(current) >= 2:
                rings.append(current)
            current = []
        if subpath is not None:
            current_subpath = subpath
        if len(points) < 2:
            continue
        if current and _distance(current[-1], points[0]) > tolerance:
            if len(current) >= 2:
                rings.append(current)
            current = []
        if not current:
            current = [points[0]]
        current.extend(points[1:])
    if len(current) >= 2:
        rings.append(current)
    # SVG fills implicitly close every open subpath.
    return [ring if ring[0] == ring[-1] else ring + [ring[0]] for ring in rings]


def _signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:]))


def _orientation(a, b, c, eps):
    value = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    return 0 if abs(value) <= eps else (1 if value > 0 else -1)


def _segments_intersect(a, b, c, d, eps):
    o1, o2 = _orientation(a, b, c, eps), _orientation(a, b, d, eps)
    o3, o4 = _orientation(c, d, a, eps), _orientation(c, d, b, eps)
    return o1 * o2 < 0 and o3 * o4 < 0


def _has_self_intersection(ring, eps):
    edges = list(zip(ring, ring[1:]))
    for i, (a, b) in enumerate(edges):
        for j in range(i + 1, len(edges)):
            if j in (i, i + 1) or (i == 0 and j == len(edges) - 1):
                continue
            c, d = edges[j]
            if _segments_intersect(a, b, c, d, eps):
                return True
    return False


def _rings_intersect(a, b, eps):
    return any(_segments_intersect(p, q, r, s, eps)
               for p, q in zip(a, a[1:]) for r, s in zip(b, b[1:]))


def _contains(ring, point):
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y):
            crossing = (x2-x1)*(y-y1)/(y2-y1) + x1
            if x < crossing:
                inside = not inside
    return inside


def _filled_area(rings, fill_rule):
    areas = [abs(_signed_area(r)) for r in rings]
    signs = [1 if _signed_area(r) > 0 else -1 for r in rings]
    parents = []
    for i, ring in enumerate(rings):
        containers = [j for j, other in enumerate(rings)
                      if i != j and areas[j] > areas[i] and _contains(other, ring[0])]
        parents.append(min(containers, key=lambda j: areas[j]) if containers else None)
    depths = []
    for i in range(len(rings)):
        depth, parent, seen = 0, parents[i], {i}
        while parent is not None:
            if parent in seen:
                raise ValueError("Cyclic ring containment")
            seen.add(parent); depth += 1; parent = parents[parent]
        depths.append(depth)
    total = 0.0
    for i, area in enumerate(areas):
        if fill_rule == "evenodd":
            total += area if depths[i] % 2 == 0 else -area
        else:
            ancestors = []
            parent = parents[i]
            while parent is not None:
                ancestors.append(parent); parent = parents[parent]
            winding_before = sum(signs[j] for j in ancestors)
            winding_after = winding_before + signs[i]
            if winding_before == 0 and winding_after != 0:
                total += area
            elif winding_before != 0 and winding_after == 0:
                total -= area
    return max(0.0, total)


def measure_filled_area(segments, fill_rule="nonzero", tolerance_mm=0.01):
    """Measure filled area from normalized-mm segments.

    Returns unresolved for self-intersecting or mutually intersecting compound
    rings. Assumes non-intersecting contours and supports nonzero/evenodd rules.
    """
    if tolerance_mm <= 0 or not math.isfinite(tolerance_mm):
        raise ValueError("tolerance_mm must be a positive finite number")
    rule = (fill_rule or "nonzero").strip().lower()
    if rule not in {"nonzero", "evenodd"}:
        return {"status": "unresolved", "area_mm2": None,
                "diagnostic": f"Unsupported fill-rule: {fill_rule!r}"}
    try:
        rings = _split_subpaths(segments, tolerance_mm)
        rings = [ring for ring in rings if len(ring) >= 4]
        if not rings:
            return {"status": "measured", "area_mm2": 0.0,
                    "ring_count": 0, "fill_rule": rule,
                    "flattening_tolerance_mm": tolerance_mm}
        for ring in rings:
            if _has_self_intersection(ring, tolerance_mm*tolerance_mm):
                raise ValueError("Self-intersecting contour is not yet supported")
        for i, ring in enumerate(rings):
            for other in rings[i+1:]:
                if _rings_intersect(ring, other, tolerance_mm*tolerance_mm):
                    raise ValueError("Intersecting compound contours are not yet supported")
        nondegenerate = [ring for ring in rings
                         if abs(_signed_area(ring)) > tolerance_mm*tolerance_mm]
        area = _filled_area(nondegenerate, rule)
        return {"status": "measured", "area_mm2": area,
                "ring_count": len(nondegenerate), "fill_rule": rule,
                "flattening_tolerance_mm": tolerance_mm}
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        return {"status": "unresolved", "area_mm2": None,
                "diagnostic": str(exc), "fill_rule": rule,
                "flattening_tolerance_mm": tolerance_mm}
