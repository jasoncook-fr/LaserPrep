from svg_paint import resolve_svg_path_paints


def _one(svg):
    return resolve_svg_path_paints(svg)[0]


def test_explicit_stroke_and_fill_are_resolved_independently():
    paint = _one(
        '<svg><path id="dual" d="M0 0L10 0" '
        'stroke="#0000ff" fill="#000000"/></svg>'
    )
    assert paint.stroke.channel == "blue"
    assert paint.fill.channel == "black"
    assert paint.stroke.status == "mapped"
    assert paint.fill.status == "mapped"


def test_inherited_group_styles_and_inline_style():
    paint = _one(
        '<svg><g stroke="blue" fill="none"><path d="M0 0L1 1" '
        'style="stroke: #00ff00"/></g></svg>'
    )
    assert paint.stroke.channel == "green"
    assert paint.fill.status == "none"


def test_hidden_ancestors_and_zero_opacity():
    hidden = _one(
        '<svg><g display="none"><path d="M0 0L1 1" stroke="red"/></g></svg>'
    )
    transparent = _one(
        '<svg><g opacity="0"><path d="M0 0L1 1" stroke="red"/></g></svg>'
    )
    assert hidden.visible is False
    assert transparent.visible is False


def test_visibility_can_be_overridden_by_child():
    paint = _one(
        '<svg><g visibility="hidden"><path d="M0 0L1 1" '
        'visibility="visible" stroke="red"/></g></svg>'
    )
    assert paint.visible is True


def test_none_and_fill_only_are_distinct():
    paint = _one(
        '<svg><path d="M0 0L1 1" fill="black" stroke="none"/></svg>'
    )
    assert paint.fill.channel == "black"
    assert paint.stroke.status == "none"


def test_rgb_and_short_hex_are_supported():
    red = _one('<svg><path d="M0 0L1 1" stroke="rgb(255,0,0)"/></svg>')
    blue = _one('<svg><path d="M0 0L1 1" stroke="#00f"/></svg>')
    assert red.stroke.channel == "red"
    assert blue.stroke.channel == "blue"


def test_orange_eighth_channel_is_recognized():
    paint = _one('<svg><path d="M0 0L1 1" stroke="#ff8000"/></svg>')
    named = _one('<svg><path d="M0 0L1 1" stroke="orange"/></svg>')
    assert paint.stroke.channel == "orange"
    assert named.stroke.channel == "orange"


def test_unsupported_colour_is_not_silently_mapped_to_black():
    paint = _one('<svg><path d="M0 0L1 1" stroke="#777777"/></svg>')
    assert paint.stroke.status == "unsupported"
    assert paint.stroke.channel is None
    assert paint.stroke.diagnostic


def test_class_and_stylesheet_rules_are_reported_as_unresolved():
    paints = resolve_svg_path_paints(
        '<svg><style>.cut { stroke: blue; }</style>'
        '<path class="cut" d="M0 0L1 1"/></svg>'
    )
    assert paints[0].stroke.status == "unresolved"
    assert any("Stylesheet rules" in item for item in paints[0].diagnostics)


def test_url_paint_is_unresolved():
    paint = _one(
        '<svg><path d="M0 0L1 1" stroke="url(#gradient)"/></svg>'
    )
    assert paint.stroke.status == "unresolved"


def test_element_without_stroke_uses_svg_default_fill_black():
    paint = _one('<svg><path d="M0 0L1 1"/></svg>')
    assert paint.fill.channel == "black"
    assert paint.stroke.status == "none"


def test_malformed_rgb_is_diagnostic_not_exception():
    paint = _one('<svg><path d="M0 0L1 1" stroke="rgb(nope,0,0)"/></svg>')
    assert paint.stroke.status == "unresolved"


def test_element_id_is_preserved():
    paint = _one(
        '<svg><path id="p1" d="M0 0L1 1" stroke="blue" fill="none"/></svg>'
    )
    assert paint.element_id == "p1"
