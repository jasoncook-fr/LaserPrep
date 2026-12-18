import tempfile
from pathlib import Path

from svg_geometry_import import import_svg_geometry


def _import(svg):
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "paint.svg"
        source.write_text(svg, encoding="utf-8")
        return import_svg_geometry(source, page_width=100, page_height=100)


def test_geometry_import_preserves_inherited_stroke_and_explicit_fill():
    paths = _import(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<g stroke="#0000ff" fill="#000000">'
        '<path id="dual" d="M1 1L2 1"/>'
        '</g></svg>'
    )
    assert len(paths) == 1
    path = paths[0]
    assert path.stroke_color == (0, 0, 255)
    assert path.fill_color == (0, 0, 0)
    assert path.stroke_enabled is True
    assert path.fill_enabled is True
    assert path.stroke_channel == "blue"
    assert path.fill_channel == "black"
    assert path.stroke_paint_status == "mapped"
    assert path.fill_paint_status == "mapped"


def test_geometry_import_keeps_unsupported_paint_unresolved():
    paths = _import(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<path d="M1 1L2 1" stroke="#777777" fill="none"/>'
        '</svg>'
    )
    assert len(paths) == 1
    path = paths[0]
    assert path.stroke_paint_status == "unsupported"
    assert path.stroke_channel is None
    assert path.stroke_enabled is False
    assert path.stroke_color is None
    assert path.fill_paint_status == "none"


def test_geometry_import_skips_invisible_paths():
    paths = _import(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<g display="none"><path d="M1 1L2 1" stroke="blue" fill="none"/>'
        '</g></svg>'
    )
    assert paths == []
