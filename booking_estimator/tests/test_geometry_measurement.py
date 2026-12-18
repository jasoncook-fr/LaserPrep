import math
from pathlib import Path
from booking_estimator.primitive_to_segments import primitive_to_segments
from booking_estimator.geometry_measurement import analyze_svg_geometry
from booking_estimator.lengths import segment_length
from booking_estimator.geometry import Matrix
from booking_estimator.geometry_pipeline import transform_segment


def test_closed_polygon_closes():
    seg=primitive_to_segments("polygon",{"points":[(0,0),(10,0),(10,10)]})
    assert len(seg)==3
    assert seg[-1]["end"]==(0,0)


def test_circle_is_four_arcs():
    seg=primitive_to_segments("circle",{"cx":0,"cy":0,"r":5})
    assert len(seg)==4 and all(s["type"]=="arc" for s in seg)


def test_rect_rounding_radius_clamped():
    seg=primitive_to_segments("rect",{"x":0,"y":0,"width":10,"height":8,"rx":8,"ry":8})
    assert len(seg)==8


def test_measurement_circle_mm():
    result=analyze_svg_geometry('<svg width="10mm" height="10mm" viewBox="0 0 10 10"><circle id="c" cx="5" cy="5" r="2"/></svg>')
    assert len(result["elements"])==1
    assert math.isclose(result["elements"][0]["length_mm"],2*math.pi*2,rel_tol=1e-6)


def test_mixed_shapes_and_transforms():
    svg='<svg width="100mm" height="100mm" viewBox="0 0 100 100"><g transform="translate(10 10)"><rect id="r" width="10" height="5"/><path id="p" d="M0 0 L3 4"/></g></svg>'
    result=analyze_svg_geometry(svg)
    assert len(result["elements"])==2
    assert math.isclose(result["total_length_mm"],30+5,rel_tol=1e-6)
    assert result["warnings"]==[]


def test_affine_transformed_arc_length():
    arc={"type":"arc","start":(1,0),"rx":1,"ry":1,"rotation":0,"large_arc":0,"sweep":1,"end":(0,1)}
    transformed=transform_segment(Matrix(a=2,d=1),arc)
    assert transformed["type"]=="transformed_arc"
    assert math.isclose(segment_length(transformed),2.422112055,rel_tol=1e-5)


def test_hidden_geometry_is_excluded():
    svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20"><rect width="2" height="2"/><rect style="display:none" width="10" height="10"/><g visibility="hidden"><circle r="3"/></g></svg>'
    result=analyze_svg_geometry(svg)
    assert len(result["elements"])==1
    assert math.isclose(result["total_length_mm"],8,rel_tol=1e-6)


def test_definition_geometry_is_not_measured_and_warned():
    svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20"><defs><rect id="unused" width="10" height="10"/></defs><rect width="2" height="2"/></svg>'
    result=analyze_svg_geometry(svg)
    assert len(result["elements"])==1
    assert any(w.get("source_id")=="unused" for w in result["warnings"])


def test_text_and_use_report_coverage_warnings():
    svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20"><text id="label">abc</text><use href="#shape"/></svg>'
    result=analyze_svg_geometry(svg)
    assert result["elements"]==[]
    assert {w["element_type"] for w in result["warnings"]} >= {"text", "use"}



def test_coverage_status_complete_for_supported_clean_svg():
    result=analyze_svg_geometry('<svg width="10mm" height="10mm" viewBox="0 0 10 10"><rect width="2" height="2"/></svg>')
    assert result["coverage_complete"] is True
    assert result["coverage_status"] == "complete"
    assert result["warning_count"] == 0
    assert result["measured_element_count"] == 1


def test_coverage_status_partial_for_unmeasured_text():
    result=analyze_svg_geometry('<svg width="10mm" height="10mm" viewBox="0 0 10 10"><rect width="2" height="2"/><text>test</text></svg>')
    assert result["coverage_complete"] is False
    assert result["coverage_status"] == "partial"
    assert result["warning_count"] >= 1
    assert "text" in result["warning_element_types"]


def test_nonpositive_tolerance_rejected():
    import pytest
    with pytest.raises(ValueError, match="tolerance_mm must be positive"):
        analyze_svg_geometry('<svg width="10mm" height="10mm"/>', tolerance_mm=0)


def test_non_drawing_svg_structural_elements_do_not_trigger_coverage_warning():
    svg='<svg width="10mm" height="10mm" viewBox="0 0 10 10"><!-- comment --><defs><linearGradient id="g"><stop offset="0"/></linearGradient></defs><style>.x{fill:red}</style><rect class="x" width="2" height="2"/></svg>'
    result=analyze_svg_geometry(svg)
    assert result["coverage_status"] == "complete"
    assert result["warnings"] == []


def test_unknown_element_is_reported_without_crashing():
    svg='<svg width="10mm" height="10mm" viewBox="0 0 10 10"><customthing id="x"/></svg>'
    result=analyze_svg_geometry(svg)
    assert result["coverage_status"] == "partial"
    assert any(w["source_id"] == "x" for w in result["warnings"])



def test_segment_statistics_for_mixed_geometry():
    svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20"><rect width="2" height="2"/><path d="M0 0 Q1 2 2 0 C3 0 4 1 5 1"/><circle cx="5" cy="5" r="1"/></svg>'
    result=analyze_svg_geometry(svg)
    assert result["total_segment_count"] == sum(result["segment_type_counts"].values())
    assert result["segment_type_counts"]["line"] == 4
    assert result["segment_type_counts"]["quadratic"] == 1
    assert result["segment_type_counts"]["cubic"] == 1
    assert result["segment_type_counts"]["transformed_arc"] == 4
    assert result["measured_element_count"] == 3
    assert all(e["segment_count"] == sum(e["segment_type_counts"].values()) for e in result["elements"])



def test_topology_closed_polygon_and_rectangle():
    svg='<svg width="10mm" height="10mm" viewBox="0 0 10 10"><rect width="2" height="2"/><polygon points="0,0 2,0 2,2 0,2"/></svg>'
    result=analyze_svg_geometry(svg)
    assert result["elements"][0]["is_closed"] is True
    assert result["elements"][0]["is_continuous"] is True
    assert result["elements"][0]["subpath_count"] == 1
    assert result["elements"][1]["is_closed"] is True


def test_topology_open_line():
    svg='<svg width="10mm" height="10mm" viewBox="0 0 10 10"><line x1="1" y1="1" x2="5" y2="5"/></svg>'
    element=analyze_svg_geometry(svg)["elements"][0]
    assert element["is_closed"] is False
    assert element["is_continuous"] is True
    assert element["gap_count"] == 0
    assert element["subpath_count"] == 1


def test_topology_disconnected_path_segments():
    svg='<svg width="10mm" height="10mm" viewBox="0 0 10 10"><path d="M0 0 L1 0 M4 4 L5 4"/></svg>'
    element=analyze_svg_geometry(svg)["elements"][0]
    assert element["is_continuous"] is False
    assert element["gap_count"] == 1
    assert element["subpath_count"] == 2
    assert element["is_closed"] is False



def test_element_and_document_bounds_for_rect():
    svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20"><rect id="a" x="2" y="3" width="4" height="5"/><rect id="b" x="10" y="1" width="2" height="2"/></svg>'
    result=analyze_svg_geometry(svg)
    a,b=result["elements"]
    assert a["min_x_mm"] == 2 and a["min_y_mm"] == 3
    assert a["width_mm"] == 4 and a["height_mm"] == 5
    assert result["min_x_mm"] == 2 and result["min_y_mm"] == 1
    assert result["max_x_mm"] == 12 and result["max_y_mm"] == 8
    assert result["width_mm"] == 10 and result["height_mm"] == 7
    assert result["area_mm2"] == 70


def test_bounds_include_curve_control_points_conservatively():
    svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20"><path d="M0 0 C0 10 10 10 10 0"/></svg>'
    e=analyze_svg_geometry(svg)["elements"][0]
    assert e["min_x_mm"] == 0 and e["max_x_mm"] == 10
    assert e["min_y_mm"] == 0 and e["max_y_mm"] == 10



def test_sodipodi_namedview_metadata_fixture_is_ignored():
    fixture = Path(__file__).parent / "fixtures" / "sodipodi_namedview.svg"
    result = analyze_svg_geometry(fixture.read_text(encoding="utf-8"))
    assert result["coverage_status"] == "complete"
    assert result["warnings"] == []
    assert result["measured_element_count"] == 1


def test_inkscape_page_metadata_fixture_is_ignored():
    fixture = Path(__file__).parent / "fixtures" / "inkscape_page_metadata.svg"
    result = analyze_svg_geometry(fixture.read_text(encoding="utf-8"))
    assert result["coverage_status"] == "complete"
    assert result["warnings"] == []
    assert result["measured_element_count"] == 1


def test_editor_metadata_names_are_only_ignored_in_their_known_namespaces():
    svg = """<svg xmlns="http://www.w3.org/2000/svg"
        xmlns:other="urn:unrecognized" width="10mm" height="10mm"
        viewBox="0 0 10 10">
        <other:namedview id="not-sodipodi-metadata"/>
        <rect width="2" height="2"/>
    </svg>"""
    result = analyze_svg_geometry(svg)
    assert result["coverage_status"] == "partial"
    assert any(w["source_id"] == "not-sodipodi-metadata" for w in result["warnings"])

    
def test_fill_area_is_reported_separately_from_stroke_length():
    svg = '<svg width="20mm" height="20mm" viewBox="0 0 20 20"><path id="filled" d="M1 1 L5 1 L5 4 L1 4 Z" fill="black" stroke="blue"/></svg>'
    element = analyze_svg_geometry(svg)["elements"][0]
    assert element["fill_area_status"] == "measured"
    assert math.isclose(element["fill_area_mm2"], 12.0, abs_tol=1e-8)
    assert element["length_mm"] == 14.0
    assert element["fill_rule"] == "nonzero"


def test_fill_none_is_not_measured():
    svg = '<svg width="10mm" height="10mm" viewBox="0 0 10 10"><path d="M1 1 L5 1 L5 4 Z" fill="none"/></svg>'
    element = analyze_svg_geometry(svg)["elements"][0]
    assert element["fill_area_status"] == "not_applicable"
    assert element["fill_area_mm2"] is None


def test_inherited_evenodd_fill_rule_is_applied():
    svg = '<svg width="20mm" height="20mm" viewBox="0 0 20 20"><g fill="black" fill-rule="evenodd"><path d="M0 0 L10 0 L10 10 L0 10 Z M2 2 L2 8 L8 8 L8 2 Z"/></g></svg>'
    element = analyze_svg_geometry(svg)["elements"][0]
    assert element["fill_area_status"] == "measured"
    assert math.isclose(element["fill_area_mm2"], 64.0, abs_tol=1e-8)
    assert element["fill_rule"] == "evenodd"


def test_svg_default_fill_is_black_and_measured():
    svg = '<svg width="10mm" height="10mm" viewBox="0 0 10 10"><rect width="2" height="3"/></svg>'
    element = analyze_svg_geometry(svg)["elements"][0]
    assert element["fill_area_status"] == "measured"
    assert math.isclose(element["fill_area_mm2"], 6.0, abs_tol=1e-8)


def test_fill_opacity_zero_does_not_contribute_area():
    svg = '<svg width="10mm" height="10mm" viewBox="0 0 10 10"><rect width="2" height="3" fill-opacity="0"/></svg>'
    element = analyze_svg_geometry(svg)["elements"][0]
    assert element["fill_area_status"] == "not_applicable"
    assert element["fill_area_mm2"] is None
