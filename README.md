<p align="center"><img src="assets/arafix-logo.png" alt="arafix" width="300"></p>

# arafix

[![CI](https://github.com/bio-colab/arafix/actions/workflows/ci.yml/badge.svg)](https://github.com/bio-colab/arafix/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/arafix.svg)](https://pypi.org/project/arafix/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Repair Arabic text extracted in visual order, encoded as presentation forms or damaged by encoding errors. Read native PDFs, inspect the evidence behind a repair and export text, Markdown, tables or spatial JSON.

[العربية](#arabic) · [API examples](docs/usage.md) · [القياس](docs/metrics.md) · [Changes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

**Source snapshot.** The package declares `1.2.0`. This checkout includes additional changes under `Unreleased`. Install from this checkout to reproduce its results. A published package or the [browser demo](https://bio-colab.github.io/arafix/) can differ.

## Install

Python 3.9 or later. Choose one command for a published installation.

```bash
python -m pip install arafix
python -m pip install "arafix[pypdf]"
python -m pip install "arafix[pdf]"
python -m pip install "arafix[all]"
```

| Installation | Includes |
|---|---|
| Base | Text diagnosis, repair and evaluation using the standard library |
| `[pypdf]` | PDF extraction with pypdf |
| `[pdf]` | PyMuPDF and pypdf |
| `[cmap]` | Optional fontTools support for font analysis. Install a PDF engine separately |
| `[all]` | Both PDF engines and fontTools |

For the local source, run `python -m pip install -e ".[all]"` from the project root. Development tools are in `.[dev]`. The base package includes a limited OpenType parser. Image-only scans need an external OCR step.

## Start with text

```python
import arafix

assert arafix.fix("ﺎﺒﺣﺮﻣ") == "مرحبا"
result = arafix.repair_text("ةيبرعلا ةغللا 123")
assert result.text == "123 اللغة العربية"
print(result.diagnosis.summary(), result.confidence)
print([stage.value for stage in result.stages_applied])
```

Use `diagnose(text)` to inspect a string without applying repairs. Use `repair_blocks` for separate cells or lines whose order must stay independent. Confidence measures rule evidence. Verify accuracy against a reference when one is available.

## Extract once and reuse the result

This example runs from the repository root. Replace the fixture path with your PDF.

```python
import arafix

path = "tests/fixtures/real_pdf_narrative/file.pdf"
cfg = arafix.PipelineConfig(preserve_spatial_bboxes=True)
doc = arafix.extract_pdf(path, cfg)
print(doc.metadata["extractor"], len(doc.pages), doc.confidence)
for page in doc.pages:
    print(page.page_number, page.n_columns, page.text[:80])

text = doc.text
markdown = doc.to_markdown()
context = doc.to_llm_text(strip_tashkeel=False)
rag_json = doc.to_rag_json(max_chars=1200)
for table in doc.tables:
    print(table.to_csv())
```

For one output, use `read(path)`, `read_markdown(path)`, `read_llm(path)` or `extract_pdf_rag(path)`. Each helper extracts the file again. Token counts depend on the tokenizer and the document. Removing vowel marks changes the text.

## Command line

Run these examples from the project root. Global `-e` goes before the subcommand. `python -m arafix` and the installed `arafix` command use the same CLI.

```bash
python -m arafix text "ﺎﺒﺣﺮﻣ"
python -m arafix explain "ﺎﺒﺣﺮﻣ" --json
python -m arafix diagnose tests/fixtures/real_pdf_narrative/file.pdf -n 1 --json
python -m arafix -e pypdf extract tests/fixtures/real_pdf_narrative/file.pdf -o out.txt
python -m arafix extract tests/fixtures/real_pdf_narrative/file.pdf --format markdown -o out.md
python -m arafix extract tests/fixtures/real_pdf_narrative/file.pdf --format llm --strip-tashkeel -o context.txt
python -m arafix fonts tests/fixtures/real_pdf_narrative/file.pdf
python -m arafix eval tests/fixtures/real_pdf_narrative/file.pdf --truth tests/fixtures/real_pdf_narrative/original.txt --scientific
```

`arafix blocks` reads one block per line from standard input. `arafix eval --compare` ranks available extraction paths by CER. For the same layout and vocabulary settings as your extraction, evaluate `doc.text` directly or use `scripts/eval_unified.py`. See [measurement details](docs/metrics.md).

<a id="arabic"></a>

## استرجاع النص العربي من ملفات PDF

ابدأ بتحديد نوع المدخل. إذا استطعت تحديد النص في قارئ PDF لكنك حصلت عند نسخه على حروف معكوسة أو أشكال عرض، جرّب استخراج الملف مباشرة. قد تكشف إحداثيات الحروف والخطوط المضمّنة ما يستحيل استعادته من النص المنسوخ وحده.

| المدخل أو الهدف | المسار المناسب |
|---|---|
| نص منسوخ | `fix` للناتج أو `repair_text` للتشخيص والثقة والمراحل |
| خلايا منفصلة | `repair_blocks` حتى لا يعكس الإصلاح ترتيب الخلايا |
| ملف PDF ذو طبقة نصية | `extract_pdf` مع `[pdf]` أو `[pypdf]` |
| صفحة مصوّرة بلا طبقة نص | استخدم OCR خارجياً أولاً |
| رموز مجهولة أو مربعات | افحص الخطوط عبر `arafix fonts`. قد يتعذر تحديد الحرف إذا غاب الدليل |
| مستند طويل | `iter_extract_pdf` عند الاكتفاء بنتائج الصفحات المستقلة |
| استرجاع مقاطع بمراجع مكانية | `extract_pdf_rag` أو استخراج واحد مع `preserve_spatial_bboxes=True` |

### تثبيت النسخة المحلية

من مجلد المشروع شغّل `python -m pip install -e ".[pdf]"`. لإصلاح السلاسل فقط يكفي `python -m pip install -e .`. أضف `[all]` عند الحاجة إلى fontTools أيضاً.

### مراجعة التغييرات والرجوع إلى الأصل

```python
from arafix import PipelineConfig, repair_text

result = repair_text("ﺎﺒﺣﺮﻣ", PipelineConfig(audit_mode="full"))
print(result.text)
print(result.audit.to_json())
patch = result.reversible_patch
assert patch is not None
assert patch.revert(result.text) == result.original
```

التدقيق متوقف افتراضياً. يتيح `summary` متابعة القرارات، ويضيف `full` تفاصيل التعديلات والرقعة عند توفرها. تعامل مع السجل الكامل كبيانات حساسة لأنه قد يتضمن نصاً من الوثيقة. الرجوع يخص النص الذي دخل عملية الإصلاح، ولا يعيد بناء ملف PDF.

### قراءة النتائج

هذه نتائج التشغيل المحلي بالإعدادات الافتراضية مقابل النصين الأصليين المرفقين. كلما انخفض معدل الخطأ تحسّنت المطابقة.

| الملف | خطأ المحارف CER | خطأ الكلمات WER | خطأ الحروف العربية فقط |
|---|---:|---:|---:|
| `file.pdf` | 1.35% | 1.55% | 0.02% |
| `iraq_constitution.pdf` | 2.07% | 12.52% | 0.82% |

يؤثر موضع المسافة وعلامات الترقيم في WER حتى لو بقيت الحروف نفسها. هاتان العيّنتان لا تكفيان لتقدير الدقة على ملف جديد. راجع [طريقة القياس والحدود](docs/metrics.md) و[خيارات المحركات والتصدير](docs/usage.md).

### حدود الاستخدام

- يعتمد اختيار الاتجاه وترتيب الأعمدة على الأدلة المتاحة. راجع الصفحات المختلطة والجداول المعقدة قبل الاعتماد على ترتيبها.
- لا تتولى المكتبة التدقيق الإملائي العام أو قراءة الصور. وقد يبقى الرمز مجهولاً عند تعارض خرائط الخطوط.
- يفضّل `auto` محرك PyMuPDF عند توافره، ثم يجرب pypdf في التثبيت القياسي. راجع `doc.metadata["extractor"]` لمعرفة المحرك المستخدم.
- يستخدم [العرض في المتصفح](https://bio-colab.github.io/arafix/) ‏PDF.js وPyodide ومكتبات تُحمّل عبر الشبكة. شغّل أمثلة بايثون المحلية لإعادة قياس نتائج الجدول.

## Project resources

[Development](CONTRIBUTING.md) · [Release checks](DEPLOY.md) · [Roadmap](TODO.md) · [Security](SECURITY.md) · [Citation metadata](CITATION.cff) · [MIT license](LICENSE)

When reporting results, include the source revision, PDF engine, configuration and reference text. The [citation file](CITATION.cff) records the project authors and DOI. Identify local modifications separately.
