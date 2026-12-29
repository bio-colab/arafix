"""PipelineConfig composition: bogus values refused at construction,
not late on the PDF path or silently on the text path.

Born from a Blood port-as-audit differential (2026-12-29):
extractor/layout bogus passed repair_text and failed only in
extract_pdf; a lexicon string iterated as single characters;
enable_normalize="no" stayed truthy; wrong-type sub-configs passed
until their stage fired.
"""

from __future__ import annotations

import pytest

from arafix import repair_text
from arafix.pipeline import PipelineConfig


def test_defaults_unchanged():
    r = repair_text("مرحبا بالعالم هذا نص عربي سليم تماما", PipelineConfig())
    assert r.text.startswith("مرحبا")
    PipelineConfig(confidence_mode="density", layout="columns",
                   extractor="pymupdf", audit_mode="summary",
                   lexicon={"المجلات"}, enable_normalize=False)


@pytest.mark.parametrize("kwargs", [
    {"extractor": ""},
    {"extractor": 5},
    {"layout": "bogus"},
    {"confidence_mode": "bogus"},
    {"audit_mode": "bogus"},
    {"lexicon": "المجلات"},
    {"lexicon": 5},
    {"enable_normalize": "no"},
    {"force_reorder": 1},
    {"normalize": None},
    {"reorder": {}},
    {"layout_config": None},
    {"thresholds": {"bogus": 1}},
    {"thresholds": "high"},
])
def test_bogus_config_refused_at_construction(kwargs):
    with pytest.raises(ValueError):
        PipelineConfig(**kwargs)
