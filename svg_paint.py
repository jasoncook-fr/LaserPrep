"""Conservative SVG paint/style resolution for runtime-estimator research.

This module does not import geometry or change LaserPrep's production pipeline.
It resolves presentation attributes, inline style declarations and inherited
SVG presentation properties for path elements. Unsupported styling is surfaced
as diagnostics rather than guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import xml.etree.ElementTree as ET

from laser_palette import classify_colour

INHERITED = {
    "color", "fill", "fill-opacity", "fill-rule", "stroke",
    "stroke-opacity", "stroke-width", "stroke-linecap",
    "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray",
    "stroke-dashoffset", "visibility",
}
PRESENTATION = INHERITED | {"display", "opacity"}
DEFAULTS = {
    "color": "black", "fill": "black", "fill-opacity": "1",
    "fill-rule": "nonzero", "stroke": "none", "stroke-opacity": "1",
    "stroke-width": "1", "visibility": "visible", "display": "inline",
    "opacity": "1",
}
HEX_RE = re.compile(r"^#([0-9a-f]{3}|[0-9a-f]{6})$", re.I)
RGB_RE = re.compile(r"^rgb\(\s*([^)]*)\s*\)$", re.I)
NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255),
    "red": (255, 0, 0), "lime": (0, 255, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255),
    "cyan": (0, 255, 255), "aqua": (0, 255, 255),
    "magenta": (255, 0, 255), "fuchsia": (255, 0, 255),
    "yellow": (255, 255, 0), "orange": (255, 165, 0),
    "gray": (128, 128, 128), "grey": (128, 128, 128),
}
ORANGE_VALUES = {(255, 128, 0), (255, 165, 0)}


@dataclass
class PaintValue:
    raw: str
    rgb: tuple[int, int, int] | None = None
    channel: str | None = None
    status: str = "unresolved"
    diagnostic: str | None = None


@dataclass
class PathPaint:
    element_id: str | None
    stroke: PaintValue
    fill: PaintValue
    visible: bool
    effective_opacity: float | None
    diagnostics: list[str] = field(default_factory=list)


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _parse_style_attribute(value: str) -> tuple[dict[str, str], list[str]]:
    declarations: dict[str, str] = {}
    diagnostics: list[str] = []
    for item in value.split(";"):
        item = item.strip()
        if not item:
            continue
        if ":" not in item:
            diagnostics.append(f"Malformed inline style declaration: {item!r}")
            continue
        key, val = item.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key not in PRESENTATION:
            diagnostics.append(f"Unsupported CSS property {key!r}.")
            continue
        if "!important" in val.lower():
            diagnostics.append(f"CSS !important is not supported for {key!r}.")
            continue
        declarations[key] = val
    return declarations, diagnostics


def _local_style(element: ET.Element) -> tuple[dict[str, str], list[str]]:
    style = {key: value for key, value in element.attrib.items() if key in PRESENTATION}
    inline, diagnostics = _parse_style_attribute(element.attrib.get("style", ""))
    style.update(inline)
    if element.attrib.get("class"):
        diagnostics.append("CSS class selectors are not resolved.")
    return style, diagnostics


def _parse_opacity(value: str) -> float | None:
    try:
        result = float(value.strip().rstrip("%"))
        if value.strip().endswith("%"):
            result /= 100.0
    except ValueError:
        return None
    return result if 0.0 <= result <= 1.0 else None


def _parse_colour(value: str) -> tuple[int, int, int] | None:
    value = value.strip().lower()
    if value in ("none", "transparent"):
        return None
    if value in NAMED:
        return NAMED[value]
    match = HEX_RE.match(value)
    if match:
        digits = match.group(1)
        if len(digits) == 3:
            return tuple(int(ch * 2, 16) for ch in digits)
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    match = RGB_RE.match(value)
    if match:
        parts = [part.strip() for part in match.group(1).split(",")]
        if len(parts) != 3:
            return None
        values = []
        try:
            for part in parts:
                number = float(part[:-1]) * 2.55 if part.endswith("%") else float(part)
                if not 0 <= number <= 255:
                    return None
                values.append(round(number))
        except ValueError:
            return None
        return tuple(values)
    return None


def _paint(value: str) -> PaintValue:
    raw = value.strip()
    if raw.lower() in ("none", "transparent"):
        return PaintValue(raw=raw, status="none")
    if "url(" in raw.lower() or raw.lower() in (
        "context-fill", "context-stroke", "currentcolor"
    ):
        return PaintValue(
            raw=raw, status="unresolved",
            diagnostic="Paint servers, context paint and currentColor are unsupported.",
        )
    rgb = _parse_colour(raw)
    if rgb is None:
        return PaintValue(
            raw=raw, status="unresolved",
            diagnostic=f"Unsupported paint value {raw!r}.",
        )
    if rgb in ORANGE_VALUES:
        return PaintValue(raw=raw, rgb=rgb, channel="orange", status="mapped")
    status, name, _ = classify_colour(rgb)
    if status == "UNSUPPORTED" or name is None:
        return PaintValue(
            raw=raw, rgb=rgb, status="unsupported",
            diagnostic=f"Colour {raw!r} does not match a supported laser channel.",
        )
    return PaintValue(
        raw=raw, rgb=rgb, channel=name.lower(),
        status="mapped" if status == "OFFICIAL" else "near",
    )


def resolve_svg_path_paints(source: str | bytes | ET.Element) -> list[PathPaint]:
    """Resolve visible paint independently for each SVG path.

    Supported: inherited presentation attributes, inline style declarations,
    simple colour forms, opacity, visibility and display:none. Stylesheet rules,
    class selectors, gradients/patterns, masks, filters and use-shadow-tree
    styling are not evaluated and are explicitly diagnosed.
    """
    root = source if isinstance(source, ET.Element) else ET.fromstring(source)
    has_stylesheet = any(_tag(node) == "style" for node in root.iter())
    parent_map = {child: parent for parent in root.iter() for child in parent}
    results: list[PathPaint] = []

    for node in root.iter():
        if _tag(node) != "path":
            continue
        chain = []
        current = node
        while current is not None:
            chain.append(current)
            current = parent_map.get(current)
        chain.reverse()

        computed = dict(DEFAULTS)
        diagnostics: list[str] = []
        opacity_product: float | None = 1.0
        display_hidden = False
        for ancestor in chain:
            local, local_diagnostics = _local_style(ancestor)
            diagnostics.extend(local_diagnostics)
            for key, value in local.items():
                if key in INHERITED or key == "display":
                    computed[key] = value
            own_opacity = local.get("opacity")
            if own_opacity is not None:
                parsed_opacity = _parse_opacity(own_opacity)
                if parsed_opacity is None:
                    diagnostics.append(f"Invalid opacity value {own_opacity!r}.")
                    opacity_product = None
                elif opacity_product is not None:
                    opacity_product *= parsed_opacity
            if local.get("display", "inline").strip().lower() == "none":
                display_hidden = True

        if has_stylesheet:
            diagnostics.append("Stylesheet rules are present but are not evaluated.")
        has_class = any(element.attrib.get("class") for element in chain)
        if has_class:
            diagnostics.append("Class-based paint may be incomplete; path is unresolved.")

        visibility = computed["visibility"].strip().lower()
        visible = (
            not display_hidden and visibility not in ("hidden", "collapse")
            and opacity_product is not None and opacity_product > 0
        )

        def paint_for(key: str, opacity_key: str) -> PaintValue:
            paint = _paint(computed[key])
            alpha = _parse_opacity(computed[opacity_key])
            if alpha is None:
                paint.status = "unresolved"
                paint.diagnostic = f"Invalid {opacity_key} value {computed[opacity_key]!r}."
            elif alpha == 0:
                paint.status = "none"
            if has_stylesheet or has_class:
                paint.status = "unresolved"
                paint.diagnostic = "Paint may be affected by unsupported stylesheet/class rules."
            return paint

        stroke = paint_for("stroke", "stroke-opacity")
        fill = paint_for("fill", "fill-opacity")
        for paint in (stroke, fill):
            if paint.diagnostic:
                diagnostics.append(paint.diagnostic)
        results.append(PathPaint(
            element_id=node.attrib.get("id"), stroke=stroke, fill=fill,
            visible=visible, effective_opacity=opacity_product,
            diagnostics=sorted(set(diagnostics)),
        ))
    return results
