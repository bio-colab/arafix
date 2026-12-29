"""Threshold boundary for diagnose(): a verdict at confidence 1.0
must never come from an out-of-range threshold.

Born from a Blood port-as-audit differential (2026-12-29): negative
thresholds diagnosed clean Arabic as defective at confidence 1.0,
NaN/over-1 thresholds hid real defects, a string crashed, unknown
keys vanished. Defaults were always sound.
"""

from __future__ import annotations

import math

import pytest

from arafix.diagnose import diagnose
from arafix.types import Defect

CLEAN = "مرحبا بالعالم هذا نص عربي سليم تماما لا عيب فيه إطلاقا"
PF = "ﻣﺮﺣﺒﺎ ﺑﺎﻟﻌﺎﻟﻢ"


def test_defaults_unchanged():
    assert diagnose(CLEAN).defects == [Defect.NONE]
    assert Defect.PRESENTATION_FORMS in diagnose(PF).defects


def test_valid_override_unchanged():
    d = diagnose(PF, thresholds={"presentation_forms": 0.99})
    assert Defect.PRESENTATION_FORMS in d.defects


@pytest.mark.parametrize("thresholds", [
    {"presentation_forms": -1.0},
    {"presentation_forms": math.nan},
    {"presentation_forms": 2.0},
    {"pua": "high"},
    {"tatweel": -0.1},
    {"visual_order": -2.0},
    {"visual_order": 1.5},
    {"min_arabic_chars": -5},
    {"min_arabic_chars": math.inf},
    {"bogus_key": 0.5},
])
def test_out_of_range_thresholds_refused(thresholds):
    with pytest.raises(ValueError):
        diagnose(CLEAN, thresholds=thresholds)
