import importlib.util
import json
from pathlib import Path

import pytest

import arafix
from arafix.evaluate import EvalConfig, cer, evaluate_text, wer

_script = Path(__file__).resolve().parents[1] / "scripts" / "eval_unified.py"
_spec = importlib.util.spec_from_file_location("eval_unified", _script)
assert _spec is not None and _spec.loader is not None
eval_unified = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eval_unified)


@pytest.mark.parametrize("metric", [cer, wer])
def test_arabic_punctuation(metric):
    assert metric("a\u060c\u061b\u061f", "a", EvalConfig(ignore_punctuation=True)).distance == 0


@pytest.mark.parametrize("extra", ["+", "$", "\u20ac", "\u0301"])
def test_keep_nonpunctuation(extra):
    assert cer("x" + extra, "x", EvalConfig(ignore_punctuation=True)).distance == 1


@pytest.mark.parametrize("extra", ["\u0640", "\u200b"])
@pytest.mark.parametrize("option", ["ignore_diacritics", "ignore_orthographic_variants"])
def test_independent_switches(extra, option):
    assert cer("a" + extra, "a", EvalConfig(**{option: True})).distance == 1


@pytest.mark.parametrize(
    "ref,hyp,expected",
    [
        ("a\nb", "a", (2, "b", "")),
        ("a", "a\nb", (2, "", "b")),
        ("a\nb\nc", "a\nc", (2, "b", "")),
        ("a\nc", "a\nb\nc", (2, "", "b")),
        ("a\n\nb", "a\n\nx", (3, "b", "x")),
    ],
)
def test_lines(ref, hyp, expected):
    assert evaluate_text(ref, hyp).worst_lines == [expected]


def test_empty_gate(tmp_path):
    truth = tmp_path / "ref.txt"
    truth.write_text("", encoding="utf8")
    hyp = tmp_path / "hyp.txt"
    hyp.write_text("unexpected", encoding="utf8")
    assert eval_unified.main(["--truth", str(truth), "--text-hyp", str(hyp)]) != 0


def test_insertions_are_not_perfect():
    assert evaluate_text("", "unexpected").word_accuracy == 0


def test_clean_words(tmp_path, capsys):
    path = tmp_path / "a.txt"
    path.write_text("\u0628\u064e\u062a", encoding="utf8")
    hyp = tmp_path / "b.txt"
    hyp.write_text("\u0628\u062a", encoding="utf8")
    eval_unified.main(["--truth", str(path), "--text-hyp", str(hyp)])
    assert "WER (clean words): 0.00%" in capsys.readouterr().out


def test_linear_pdf(tmp_path, monkeypatch):
    fitz = pytest.importorskip("fitz")
    pdf = str(tmp_path / "columns.pdf")
    with fitz.open() as doc:
        page = doc.new_page()
        for i in range(12):
            for x in [60, 330]:
                page.insert_text((x, 125 + 30 * i), f"Column {x} line {i}")
        doc.save(pdf)
    ref = tmp_path / "truth.txt"
    ref.write_text(
        arafix.extract_pdf(pdf, arafix.PipelineConfig(layout="linear")).text, encoding="utf8"
    )
    out = tmp_path / "metrics.json"
    calls = []
    extract = arafix.extract_pdf

    def track(*args, **kwargs):
        calls.append(1)
        return extract(*args, **kwargs)

    monkeypatch.setattr(arafix, "extract_pdf", track)
    monkeypatch.setattr(arafix.pipeline, "extract_pdf", track)
    status = eval_unified.main(
        ["--pdf", pdf, "--layout", "linear", "--truth", str(ref), "--json-out", str(out)]
    )
    data = json.loads(Path(out).read_text("utf8"))
    assert (len(calls), data["cer"], data["wer"], status) == (1, 0, 0, 0)


def test_cli_empty_truth(tmp_path):
    from arafix.cli import main

    truth = tmp_path / "empty.txt"
    truth.write_text("", encoding="utf8")
    pdf = Path(__file__).parent / "fixtures/real_pdf_narrative/file.pdf"
    pytest.importorskip("fitz")
    assert main(["eval", str(pdf), "--truth", str(truth)]) != 0
