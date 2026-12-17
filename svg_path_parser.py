"""
LaserPrep SVG Path Parser
Version 2.2

Supports absolute and relative M/L/H/V/C/Z commands. Unsupported SVG
commands are reported explicitly rather than silently skipped.
"""

from __future__ import annotations

import re

from drawing import Point, Line, Bezier
from vector_path import VectorPath

TOKEN_RE = re.compile(
    r"[A-Za-z]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?"
)
COMMANDS = {"M", "L", "H", "V", "C", "Z",
            "m", "l", "h", "v", "c", "z"}


def tokenize(path_data: str):
    tokens = []
    for token in TOKEN_RE.findall(path_data):
        if token.isalpha():
            if token not in COMMANDS:
                raise NotImplementedError(
                    f"Unsupported SVG command: {token}"
                )
            tokens.append(token)
        else:
            tokens.append(float(token))
    return tokens


def parse_svg_path(
    path_data: str,
    stroke_color=(0, 0, 0),
    stroke_width=0.01,
    transform=None,
):
    tokens = tokenize(path_data)
    path = VectorPath()
    path.transform = transform

    current = None
    contour_start = None
    last_cmd = None
    i = 0

    while i < len(tokens):
        token = tokens[i]
        if isinstance(token, str):
            cmd = token
            last_cmd = cmd
            i += 1
        else:
            if last_cmd is None:
                raise RuntimeError("Path starts with coordinates.")
            cmd = last_cmd

        upper = cmd.upper()
        relative = cmd.islower()

        if upper == "M":
            x, y = tokens[i], tokens[i + 1]
            i += 2
            if relative and current is not None:
                x += current.x
                y += current.y
            current = Point(x, y)
            contour_start = Point(x, y)
            # Subsequent coordinate pairs after M/m are L/l.
            last_cmd = "l" if relative else "L"

        elif upper == "L":
            while i < len(tokens) and not isinstance(tokens[i], str):
                x, y = tokens[i], tokens[i + 1]
                i += 2
                if relative:
                    x += current.x
                    y += current.y
                end = Point(x, y)
                path.add(Line(current, end, stroke_color, stroke_width))
                current = end

        elif upper == "H":
            while i < len(tokens) and not isinstance(tokens[i], str):
                x = tokens[i]
                i += 1
                if relative:
                    x += current.x
                end = Point(x, current.y)
                path.add(Line(current, end, stroke_color, stroke_width))
                current = end

        elif upper == "V":
            while i < len(tokens) and not isinstance(tokens[i], str):
                y = tokens[i]
                i += 1
                if relative:
                    y += current.y
                end = Point(current.x, y)
                path.add(Line(current, end, stroke_color, stroke_width))
                current = end

        elif upper == "C":
            while i < len(tokens) and not isinstance(tokens[i], str):
                x1, y1, x2, y2, x, y = tokens[i:i + 6]
                i += 6
                if relative:
                    x1 += current.x
                    y1 += current.y
                    x2 += current.x
                    y2 += current.y
                    x += current.x
                    y += current.y
                control1 = Point(x1, y1)
                control2 = Point(x2, y2)
                end = Point(x, y)
                path.add(
                    Bezier(
                        current, control1, control2, end,
                        stroke_color, stroke_width,
                    )
                )
                current = end

        elif upper == "Z":
            if (
                contour_start is not None
                and current is not None
                and (
                    current.x != contour_start.x
                    or current.y != contour_start.y
                )
            ):
                path.add(
                    Line(
                        current, contour_start,
                        stroke_color, stroke_width,
                    )
                )
            path.close()
            current = contour_start
            contour_start = None
            last_cmd = None

    return [path]
