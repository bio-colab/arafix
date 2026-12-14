# دليل المحركات والتصدير والتدقيق

[البداية](../README.md) · [قياس الجودة](metrics.md) · [قائمة خيارات المعالجة](../src/arafix/pipeline.py)

تعمل أمثلة بايثون التالية من جذر المشروع بعد تثبيت `.[all]`. يختص المثال الأخير بتسجيل محرك داخل عملية بايثون الحالية.

## اختيار مسار الاستخراج

| الحاجة | الواجهة | الأثر |
|---|---|---|
| نص بلا PDF | `repair_text(text, config)` | يعيد `RepairResult` مع النص الأصلي والتشخيص والمراحل |
| خلايا مستقلة | `repair_blocks(blocks)` | يحافظ على ترتيب الكتل ومعرّفاتها |
| معجم مستمد من المستند أو سياق عبر الصفحات | `extract_pdf(path, config)` | يحتفظ بالصفحات ثم يطبق مراحل المستند المفعلة |
| معالجة كل صفحة عند وصولها | `iter_extract_pdf(path, config)` | يتجاوز حصاد المعجم والتقييم السياقي على مستوى المستند |
| توزيع معالجة الصفحات | `extract_pdf(path, config, workers=2)` | يجمع الصفحات الخام أولاً ثم يوزعها على عمليات مستقلة |

الواجهة التدفّقية لا تضمن سقفاً ثابتاً للذاكرة. يحتفظ محرك pypdf ببيانات الرسم للصفحات قبل تسليم النتائج، وقد تحتفظ المحركات بخرائط الخطوط. ضع تشغيل العمليات المتعددة داخل `if __name__ == "__main__":` في ملف بايثون، خصوصاً على Windows. قِس الزمن والذاكرة على ملفاتك قبل زيادة عدد العمليات.

```python
from arafix import LayoutConfig, PipelineConfig, iter_extract_pdf, repair_blocks

cells = repair_blocks([("name", "ﺎﺒﺣﺮﻣ"), ("count", "123")])
assert cells.texts == ["مرحبا", "123"]
cfg = PipelineConfig(
    extractor="pypdf",
    layout="auto",
    layout_config=LayoutConfig(reading_order="rtl"),
)
for page in iter_extract_pdf("tests/fixtures/real_pdf_narrative/file.pdf", cfg):
    print(page.page_number, page.n_columns, page.repair.confidence)
```

### المحركات والتخطيط

- `auto` يختار أول محرك متاح في سجل المحركات. في التثبيت القياسي تأتي PyMuPDF أولاً. قد يتحول طلب `pymupdf` إلى `pypdf` إذا لم تتوفر الأولى. تحقّق من `doc.metadata["extractor"]`.
- خيارات `layout` هي `auto` و`linear` و`columns` و`full`. قارن `linear` بالوضع الافتراضي إن اختلط ترتيب الأعمدة. يضبط `reading_order` ترتيب الأعمدة، وليس اتّجاه كل محرف.
- يمرر المسار إعدادات التخطيط والضوضاء والإحداثيات إلى المحركين المضمّنين. تختلف بيانات الرسم المتاحة بينهما. يعطّل `geometric_noise=None` مرشح الضوضاء. كشف المقاطع القصيرة المتكررة اختياري عبر `GeometricNoiseConfig(remove_repeated_short_spans=True)`.
- في pypdf ترتبط معلومات الخط بكائن PDF ضمن الملف. لا يكفي تشابه أسماء الخطوط لنقل خريطة `ToUnicode`. يتخطى المحلل التعيينات غير الصالحة عند فكّ UTF-16 ويحافظ على التعيينات الأخرى.
- عند استرجاع رمز خاص أو `U+FFFD` تُفضّل مطابقة اسم الخط الكامل. إذا تشابهت خرائط الخطوط وبقي الاختيار ملتبساً، قد تبقى العلامة في النص. لا يُعمّم بديل على كامل الصفحة عند اختلاف القراءات أو بقاء موضع مجهول. يمكن استرجاع جليف بعينه مع تشكيله حتى حين يتعذر التعميم.

## الجداول والنصوص المهيأة للنماذج

```python
from arafix import TableResult

table = TableResult([["قيمة", "قيمة"], ["1", "2", "3"]])
assert table.to_dict() == [{"قيمة": "1", "قيمة_2": "2", "col_2": "3"}]
print(table.to_csv())
print(table.to_markdown())
```

يستخدم `to_dict()` الصف الأول للتسميات. تُضاف لواحق رقمية للأسماء المكررة مع حجز الأسماء الأصلية، ويُنشأ `col_N` للعنوان المفقود وفق موضع يبدأ من الصفر. تُملأ الخلايا الناقصة بسلسلة فارغة. يحوّل Markdown فواصل الأسطر داخل الخلية إلى `<br>` ويضيف شرطة مائلة عكسية قبل الفاصل العمودي. اختر CSV للمحافظة على فواصل الأسطر الأصلية. يتطلب `to_dataframe()` تثبيت pandas بشكل منفصل.

يعتمد `to_llm_text()` على Markdown للصفحات ويستبعد الترويسات والتذييلات المكتشفة. يزيل `optimize_tokens=True` التطويل ويكثّف الفراغات. يتحكم `strip_tashkeel` بإزالة الحركات بصورة مستقلة. استخدم `include_page_markers=True` لإدراج أرقام الصفحات.

## مقاطع الاسترجاع المكاني

```python
import json
from arafix import extract_pdf_rag

payload = json.loads(extract_pdf_rag("tests/fixtures/real_pdf_narrative/file.pdf"))
assert payload["schema"] == "arafix.spatial-rag.v1"
for chunk in payload["chunks"][:2]:
    print(chunk["page"], chunk["role"], chunk["bbox"], chunk["text"][:60])
```

يحتوي الغلاف على `schema` و`source` و`chunking` و`chunks`. يحمل المقطع معرّفاً ونصاً وصفحة ودوراً وسياق العناوين وبيانات وصفية. الأدوار الممكنة هي `heading` و`paragraph` و`table_cell` و`page`. الإحداثيات مرتبة `[x0, y0, x1, y1]` بوحدات الصفحة، وقد يشمل المستطيل الصفحة كلها حين تغيب معلومات أدق. يفعّل `extract_pdf_rag` حفظ الإحداثيات. عند إعادة استخدام وثيقة اطلب `preserve_spatial_bboxes=True` وقت الاستخراج.

يجب أن يكون `max_chars` موجباً وافتراضه 1200. يستخدمه التجميع عند ضم الأسطر، وقد يتجاوزه سطر طويل أو خلية واحدة. لا يحتاج إنشاء المقاطع إلى نموذج تضمين أو قاعدة متجهات.

## Audit and recovery

Use `PipelineConfig(audit_mode="summary")` for stage decisions, or `"full"` for changed spans and available reversible patches. The default `"off"` leaves `result.audit` unset. The audit schema is `arafix.recovery-audit.v1`. A patch checks hashes against the text it was built for. A hash check alone does not authenticate the author.

| Decision | Meaning |
|---|---|
| `SAFE` | The rule has enough evidence to apply the proposed change |
| `UNCERTAIN` | The candidate remains ambiguous and the rule abstains |
| `UNSAFE` | The evidence does not support applying the candidate |

A decision concerns one operation. Other operations may still change the same input. For page-level results, inspect `page.repair.audit`. Use the final result text with the corresponding patch. Avoid sharing full logs or RAG source paths without checking their contents.

## Context and evidence

عند تفعيل `enable_context_scoring=True` في `extract_pdf` دون تمرير نموذج، تبني المكتبة نموذجاً من صفحات المستند. يظل الخيار معطلاً افتراضياً. أما `repair_text` فيمكن تزويده بنموذج صريح كما في المثال أدناه.

`DocumentContext` collects word frequencies and local sequence statistics. In the context path, `CandidateGenerator` proposes alternatives. `NegativeEvidenceModel` checks protected spans such as identifiers and URLs. `EvidenceFusion` combines the signals and returns a decision. Document frequency alone does not authorize a replacement.

```python
from arafix import DocumentContext, PipelineConfig, repair_text

context = DocumentContext.from_texts(["نناقش الطاقة المتجددة في العراق."] * 4)
result = repair_text(
    "نناقش الطاقة المتجدة في العراق.",
    PipelineConfig(
        context_model=context,
        enable_context_scoring=True,
        audit_mode="full",
    ),
)
assert result.text == "نناقش الطاقة المتجددة في العراق."
```

To add an explicit confusion source without enabling it by accident, inject it into the pipeline:

```python
from arafix import (
    CandidateGenerator, CharacterConfusionModel, Confusion,
    DocumentContext, PipelineConfig, repair_text,
)

confusions = CharacterConfusionModel([
    Confusion("ة", "ه", source="font-specific", cost=0.7),
])
context = DocumentContext.from_texts(
    ["نناقش الطاقة المتجددة في العراق."] * 4,
    candidate_generator=CandidateGenerator(confusion_model=confusions),
)
config = PipelineConfig(
    enable_context_scoring=True,
    context_model=context,
)
result = repair_text("نناقش الطاقة المتجدة في العراق.", config)
```

The closed PDF list is similarly available through `CandidateGenerator.with_pdf_confusions()`. Glyph evidence can be supplied as `GlyphEvidence` to the generator, but it remains evidence only; without a labeled fixture proving normal-character CER/WER improvement, the default pipeline does not invent glyph-based repairs.

### Configuration highlights

```python
from arafix import PipelineConfig, NormalizeConfig, ReorderConfig, repair_text

cfg = PipelineConfig(
    use_core_lexicon=True,          # embedded micro-lexicon for ambiguous لا/ال
    enable_lam_alef_repair=True,
    normalize=NormalizeConfig(
        strip_tatweel_in_pf_runs=True,
        fold_pdf_homoglyphs=True,   # set False for intentional Farsi Yeh
    ),
    reorder=ReorderConfig(
        smart_ltr_restore=True,
        normalize_page_ranges=True,
        repair_ltr_parens=True,
        relocate_sentence_punct=True,
    ),
)
repair_text("ﺎﺒﺣﺮﻣ", cfg)
```
### Register an extractor

A registered class supplies a name, a page iterator and embedded font bytes keyed by font name. Override `available()` if the adapter needs an optional package. `metadata(path)` is optional. A minimal adapter for an in-memory test is shown below.

```python
from arafix import Extractor, RawPage, PipelineConfig, extract_pdf, register

@register
class FixtureEngine(Extractor):
    name = "fixture-example"

    def pages(self, path):
        yield RawPage(number=1, text="ﺎﺒﺣﺮﻣ")

    def font_bytes(self, path):
        return {}

doc = extract_pdf("fixture", PipelineConfig(extractor="fixture-example"))
assert doc.pages[0].text == "مرحبا"
```

Registration changes the process-wide extractor registry. Use a distinct name. See [the adapter contract](../src/arafix/extractors/base.py) and [the configuration resolver](../src/arafix/pipeline.py).
