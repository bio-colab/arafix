"""Crafted-font boundary for the binary cmap/GSUB parsers.

Born from a Blood port-as-audit differential (2026-12-29): the
zero-dependency parsers read untrusted embedded-font bytes, so
amplification and recursion must be capped by the spaces they index
(Unicode codepoints, u16 glyph ids), not by the input size.
Well-formed fonts are unaffected.
"""

from __future__ import annotations

import struct

from arafix.cmap import _parse_cmap_subtable, _parse_coverage, _parse_gsub_subtable


def _fmt12(groups):
    body = b"".join(struct.pack(">III", *g) for g in groups)
    return struct.pack(">HHIHHI", 12, 0, 16 + len(body), 0, 0, len(groups)) + body


def test_fmt12_valid_unchanged():
    sub = _fmt12([(0x627, 0x62A, 10), (0x41, 0x43, 1)])
    assert _parse_cmap_subtable(sub) == {
        0x627: 10, 0x628: 11, 0x629: 12, 0x62A: 13, 0x41: 1, 0x42: 2, 0x43: 3,
    }


def test_fmt12_beyond_unicode_skipped():
    sub = _fmt12([(0x110000, 0x110010, 5), (0x41, 0x41, 7)])
    assert _parse_cmap_subtable(sub) == {0x41: 7}


def test_fmt12_amplification_capped():
    # 976 crafted bytes must not become 5.24M map entries.
    sub = _fmt12([(i * 0x10000, i * 0x10000 + 0xFFFF, 1) for i in range(80)])
    result = _parse_cmap_subtable(sub)
    assert len(result) <= 0x110000


def test_coverage_fmt2_amplification_capped():
    cov = struct.pack(">HH", 2, 100) + b"".join(
        struct.pack(">HHH", 0, 0xFFFF, 0) for _ in range(100)
    )
    assert len(_parse_coverage(cov, 0)) <= 0x10000


def test_coverage_valid_unchanged():
    cov = struct.pack(">HH", 2, 2) + struct.pack(">HHH", 10, 12, 0) \
        + struct.pack(">HHH", 20, 21, 3)
    assert _parse_coverage(cov, 0) == [10, 11, 12, 20, 21]


def test_gsub_extension_self_reference_no_crash():
    gsub = struct.pack(">HHI", 1, 7, 0) + b"\x00" * 16
    assert _parse_gsub_subtable(gsub, 0, 7) == ([], [], [])


def test_gsub_extension_long_chain_no_crash():
    n = 5000
    gsub = b"".join(struct.pack(">HHI", 1, 7, 8) for _ in range(n)) \
        + struct.pack(">HHI", 1, 1, 0) + b"\x00" * 8
    assert _parse_gsub_subtable(gsub, 0, 7) == ([], [], [])
