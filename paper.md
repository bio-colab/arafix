---
title: 'arafix: Evidence-Based Recovery of Broken Arabic Text from Native PDFs'
tags:
  - Python
  - Arabic
  - PDF
  - text extraction
  - Unicode
  - bidirectional text
  - natural language processing
authors:
  - name: Elias Sharar
    orcid: 0009-0004-8402-4399
    corresponding: true
    affiliation: 1
affiliations:
 - name: Independent researcher, Iraq
   index: 1
date: 29 December 2026
bibliography: paper.bib
---

# Summary

`arafix` is a Python library and command-line tool that recovers Arabic text
from native (non-scanned) PDF documents whose embedded text layer is damaged.
Such damage is routine in Arabic scholarly and administrative corpora: glyphs
are stored as isolated presentation forms instead of logical characters, lines
are emitted in visual rather than logical order, legacy encodings surface as
mojibake, lam-alef ligatures are transposed, and broken ToUnicode maps or
embedded-font CMaps return private-use or empty codepoints. General-purpose
extractors faithfully return this damaged text, and optical character
recognition discards the embedded text layer entirely, at far higher cost and
with its own error profile.

The library follows a diagnose-first design. A diagnostic stage measures
signals such as presentation-form ratio, private-use ratio, tatweel density,
and visual-order score, and reports which defects are present with a
confidence value. Repair then applies only the stages the evidence supports:
presentation-form normalization, cluster-aware handling of diacritics,
bidirectional reordering with protected left-to-right islands (page ranges,
currencies, numbers, and sentence punctuation), mojibake recovery for UTF-8
and legacy Arabic encodings, lexicon-supported lam-alef correction, and
geometric layout analysis for multi-column right-to-left pages, headers,
footers, and simple tables. Every decision carries evidence and confidence,
and the repair is conservative by construction: characters are never invented,
and clean text is returned unchanged.

The core text stages depend only on the Python standard library. Optional
extras add PDF extraction engines and font analysis. The package is published
on PyPI and installs with `pip install arafix`, with `pip install
"arafix[pdf]"` for PDF extraction.

# Statement of need

Arabic research corpora — theses, journal articles, official gazettes,
constitutional and legal texts — are overwhelmingly distributed as native
PDFs, yet their text layers frequently cannot be searched, quoted, indexed,
or fed to language models without recovery work. The failure is specific to
how Arabic shaping and the Unicode bidirectional algorithm [@uax9] interact
with PDF text extraction [@iso32000]: extraction order and glyph identity,
not the visual rendering, are what break. Researchers currently choose
between accepting corrupted extraction, hand-cleaning documents, or running
OCR over pages whose text was never an image.

`arafix` addresses this gap for researchers in Arabic digital humanities,
computational linguistics, information retrieval, and document analysis who
need trustworthy text from existing Arabic PDFs. Its diagnostic stage is
equally important to the repair stages: knowing *which* defect a document has,
and with what confidence, determines whether repair, re-extraction, or OCR is
the honest route, and prevents silent corruption of downstream corpora.

# State of the field

PDF extraction libraries such as PyMuPDF [@pymupdf] and pypdf [@pypdf] return
the embedded text layer as stored; they do not diagnose or repair
script-specific damage. Arabic shaping and bidirectional display libraries
solve the inverse problem — preparing logical text for rendering — and
applying them to already-damaged extraction can compound the corruption.
OCR engines treat every page as an image, losing the embedded layer and
introducing recognition errors on text that was machine-readable in
principle. `arafix` occupies the space between extraction and OCR: it assumes
a native text layer exists, measures how it is broken, and repairs it with
auditable, evidence-gated transformations. Where the layer is absent or
unrecoverable, diagnosis says so rather than fabricating text.

# Software design

The pipeline is a graded ladder rather than a single transformation. Diagnosis
produces a defect set and confidence from measurable signals; configuration
is explicit and validated at construction, so malformed thresholds, modes, or
sub-configurations fail loudly instead of silently changing verdicts. Repair
stages are independently switchable and ordered so that normalization precedes
reordering and lexicon decisions see normalized text. Layout analysis works
from glyph geometry — column gutters, line clustering, header and footer
bands — rather than from extracted line order, which is itself one of the
defects. An optional zero-dependency OpenType parser inspects embedded-font
CMap and GSUB tables when ToUnicode information is broken, with hard caps on
crafted-font amplification and extension recursion. Audit mode records the
evidence behind each decision, and an evaluation command reports character
and word error rates against a reference text.

Correctness is guarded by an extensive test suite, including hardening tests
for malformed input at every public boundary: non-finite geometry, out-of-range
configuration, lone surrogates, and crafted font tables are refused or read
as no evidence, never silently converted into wrong text.

# Research impact statement

The software was developed against real Arabic documents, including legal and
academic texts, and its repository documents measured character and word
error rates on reference documents together with the limits of those
measurements. It is distributed through PyPI, archived with a DOI
[@arafixzenodo], and provides a browser demonstration so that researchers can
evaluate it on their own files before installing. Its intended impact is to
make existing Arabic PDF corpora usable for search, citation, corpus
linguistics, and language-model training data without re-digitization.

# AI usage disclosure

Generative AI assistance was used during development, including code review,
differential testing of decision cores against strict-typed reimplementations,
and drafting of documentation and this paper. The author reviewed, edited,
and validated all AI-assisted outputs, made the core design decisions, and
verified behavior with the test suite before release.

# Acknowledgements

The author thanks the maintainers of the open-source PDF and Unicode tooling
on which this work builds. No financial support was received for this work.

# References
