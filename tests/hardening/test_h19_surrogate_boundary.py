"""Scalar boundary: lone surrogates must not poison repaired output.

Born from a Blood port-as-audit differential (2026-12-29): Python
str admits lone surrogates and every transform passed them through,
so repair_text output could not be encoded as UTF-8 and audit
sha256 crashed. Corrupt codepoints become U+FFFD at the boundary;
well-formed text is untouched.
"""

from __future__ import annotations

from arafix import repair_text
from arafix.audit import sha256_text
from arafix.normalize import normalize_text
from arafix.order import fix_order, reverse_visual_line

BAD = "مرحبا\ud800بالعالم هذا نص عربي سليم تماما"


def test_well_formed_unchanged():
    assert normalize_text("مرحبا بالعالم") == "مرحبا بالعالم"
    assert repair_text("مرحبا بالعالم هذا نص عربي سليم").text.startswith("مرحبا")


def test_transforms_replace_surrogates():
    for out in (normalize_text(BAD), fix_order(BAD), reverse_visual_line(BAD)):
        assert "\ud800" not in out
        out.encode("utf-8")  # must not raise


def test_repair_output_encodable():
    result = repair_text(BAD)
    assert "\ud800" not in result.text
    result.text.encode("utf-8")


def test_audit_hash_tolerates_surrogates():
    digest = sha256_text(BAD)
    assert len(digest) == 64
