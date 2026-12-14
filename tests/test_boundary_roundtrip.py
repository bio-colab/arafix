import pytest

from arafix.cmap import GlyphMap
from arafix.extractors.base import RawPage
from arafix.extractors.pypdf_extractor import PyPDFExtractor, _parse_tounicode_cmap
from arafix.pipeline import (
    PipelineConfig,
    _extract_one_page,
    _recover_broken_cmap_page,
    extract_pdf,
)
from arafix.types import TableResult

PUA = "\ue000"
A = "\u0627"
B = "\u0628"


def recover(fonts, maps, text=PUA):
    glyphs = [
        (100, 50 + 15 * i, text, 12, i, 1, font, (50, 80, 62, 105)) for i, font in enumerate(fonts)
    ]
    raw = RawPage(1, text * len(fonts), glyphs=glyphs)
    return _recover_broken_cmap_page(raw, {k: GlyphMap(k, by_id={1: v}) for k, v in maps.items()})


@pytest.mark.parametrize("font,expected", [("AAAAAA+Book", A), ("Book", PUA)])
def test_subset(font, expected):
    page, _ = recover([font], {"AAAAAA+Book": A, "BBBBBB+Book": B})
    assert page.text == expected


def test_partial():
    page, n = recover(["Book", "Other"], {"Book": A})
    assert n == 1
    assert page.text.count(PUA) >= 1


def test_mark():
    page, _ = recover(["Book"], {"Book": B}, PUA + "\u064e")
    assert page.glyphs[0][2] == B + "\u064e"


def test_bbox():
    page, _ = recover(["Book"], {"Book": B})
    result = _extract_one_page(page, PipelineConfig(preserve_spatial_bboxes=True))
    assert result.layout.lines[0].glyphs[0].bbox == (50, 80, 62, 105)


def test_columns():
    data = ["10", "20", "30", "40", "50"]
    table = TableResult([[A, A, A + "_2", ""], data])
    assert list(table.to_dict()[0].values()) == data


def test_markdown():
    md = TableResult([["x"], ["a\r\nb|c"]]).to_markdown()
    assert len(md.splitlines()) == 3 and r"a<br>b\|c" in md


def test_range():
    mapping, _ = _parse_tounicode_cmap(
        b"1 beginbfchar <01><0627> endbfchar 1 beginbfrange <02><03><DBFFDFFF> endbfrange"
    )
    assert mapping == {1: A, 2: chr(0x10FFFF)}


def test_utf8():
    mapping, _ = _parse_tounicode_cmap(
        b"3 beginbfchar <01><D800> <02><0628> <03><D83DDE00> endbfchar"
    )
    assert "".join(mapping.values()).encode() == (B + "\U0001f600").encode()


def test_font_isolation():
    class Stream:
        def get_data(self):
            return b"1 beginbfchar <41><0627> endbfchar"

    engine = PyPDFExtractor()
    shared = {}
    first = engine._build_font_info({"/BaseFont": "/AAAAAA+Book", "/ToUnicode": Stream()}, shared)
    second = engine._build_font_info({"/BaseFont": "/BBBBBB+Book"}, shared)
    assert first.to_unicode[65] == A
    assert 65 not in second.to_unicode


@pytest.mark.parametrize("engine", ["pymupdf", "pypdf"])
def test_pdf_options(tmp_path, engine):
    fitz = pytest.importorskip("fitz")
    pytest.importorskip("pypdf")
    path = str(tmp_path / "test.pdf")
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((70, 150), "KEEP")
        page.insert_text((300, 400), "MARK", fontsize=24, rotate=90, color=(0.8, 0.8, 0.8))
        pdf.save(path)
    doc = extract_pdf(path, PipelineConfig(extractor=engine, preserve_spatial_bboxes=True))
    assert doc.pages[0].layout.lines[0].glyphs[0].bbox is not None
    if engine == "pymupdf":
        assert doc.metadata.get("geometric_noise_spans_removed") == 1
        assert doc.text.strip() == "KEEP"
        unfiltered = extract_pdf(path, PipelineConfig(extractor=engine, geometric_noise=None))
        assert len(unfiltered.text.strip()) > 4


def test_pdf_range_preserves_valid_neighbor(tmp_path):
    fitz = pytest.importorskip("fitz")
    pytest.importorskip("pypdf")
    path = str(tmp_path / "range.pdf")
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((70, 150), "A")
        font = page.get_fonts()[0][0]
        ref = pdf.get_new_xref()
        pdf.update_object(ref, "<<>>")
        pdf.update_stream(
            ref,
            b"begincmap\n1 begincodespacerange <00><FF> endcodespacerange\n"
            b"1 beginbfchar <41><0628> endbfchar\n"
            b"1 beginbfrange <42><43><DBFFDFFF> endbfrange\nendcmap",
        )
        pdf.xref_set_key(font, "ToUnicode", f"{ref} 0 R")
        pdf.save(path)
    doc = extract_pdf(path, PipelineConfig(extractor="pypdf"))
    assert doc.text.strip() == B
