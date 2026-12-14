"""Run from the checkout root with both PDF engines installed. Write CSV to stdout."""

from __future__ import annotations

import csv
import sys
from itertools import product
from pathlib import Path

from arafix import PipelineConfig, cer, cer_letters_only, extract_pdf, wer

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "real_pdf_narrative"
REFERENCES = {"file": "original", "iraq_constitution": "iraq_constitution_original"}


def main() -> None:
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "engine",
            "pdf_confusions",
            "context",
            "mixed_lines",
            "flank_marks",
            "document",
            "chars",
            "errors",
            "words",
            "word_errors",
            "letters",
            "letter_errors",
        ]
    )
    for engine in ("pymupdf", "pypdf"):
        for flags in product((False, True), repeat=4):
            cfg = PipelineConfig(
                extractor=engine,
                enable_pdf_confusion_repair=flags[0],
                enable_context_scoring=flags[1],
                rescue_mixed_lines=flags[2],
                forward_flank_marks=flags[3],
            )
            for pdf, reference in REFERENCES.items():
                doc = extract_pdf(str(FIXTURES / f"{pdf}.pdf"), cfg)
                if doc.metadata["extractor"] != engine:
                    raise RuntimeError(f"Install both PDF engines to measure {engine}")
                ref = (FIXTURES / f"{reference}.txt").read_text(encoding="utf-8-sig")
                row = [engine, *map(int, flags), pdf]
                for metric in (cer, wer, cer_letters_only):
                    result = metric(ref, doc.text)
                    row.extend((result.length, result.distance))
                writer.writerow(row)


if __name__ == "__main__":
    main()
