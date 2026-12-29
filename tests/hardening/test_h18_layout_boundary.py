"""Layout boundary: config nonsense refused loudly, corrupt glyph
coordinates dropped as no evidence instead of destroying detection.

Born from a Blood port-as-audit differential (2026-12-29):
gutter_ratio=NaN or page_width=NaN turned every letter gap into a
gutter (15 on two columns, 29 on one), negative min_gutter_pt the
same, min_side_fraction 2/NaN silently suppressed columns, and one
inf/NaN glyph destroyed or shifted gutter detection.
"""

from __future__ import annotations

import math

import pytest

from arafix.layout import Glyph, LayoutConfig, _find_gutters, analyze_layout

TWO = [Glyph(y=float(y), x=float(x), text="ب")
       for y in range(0, 400, 20)
       for x in list(range(50, 160, 10)) + list(range(350, 460, 10))]


def test_defaults_unchanged():
    assert _find_gutters(TWO, 600, LayoutConfig()) == [250.0]
    r = analyze_layout(TWO, page_width=600, page_height=400)
    assert r.n_columns == 2


@pytest.mark.parametrize("kwargs", [
    {"gutter_ratio": math.nan},
    {"gutter_ratio": -0.1},
    {"gutter_ratio": 2.0},
    {"min_gutter_pt": -100.0},
    {"min_side_fraction": 2.0},
    {"min_side_fraction": math.nan},
    {"header_band": 2.0},
    {"footer_band": -1.0},
    {"glyph_space_percentile": 2.0},
    {"glyph_space_mode": "bogus"},
    {"reading_order": "bogus"},
    {"line_tolerance_factor": -1.0},
    {"min_table_cols": 0},
])
def test_out_of_range_config_refused(kwargs):
    with pytest.raises(ValueError):
        LayoutConfig(**kwargs)


def test_corrupt_glyph_dropped_not_destructive():
    for bad in (Glyph(y=math.inf, x=250.0, text="ب"),
                Glyph(y=math.nan, x=250.0, text="ب"),
                Glyph(y=100.0, x=math.nan, text="ب")):
        assert _find_gutters(TWO + [bad], 600, LayoutConfig()) == [250.0]
        r = analyze_layout(TWO + [bad], page_width=600, page_height=400)
        assert r.n_columns == 2


def test_nan_page_dimensions_refused():
    with pytest.raises(ValueError):
        analyze_layout(TWO, page_width=math.nan, page_height=400)
    with pytest.raises(ValueError):
        analyze_layout(TWO, page_width=600, page_height=math.inf)
