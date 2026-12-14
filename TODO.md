# TODO — خريطة طريق arafix التنفيذية

هذا الملف متتبعٌ حيّ للمهام المعتمدة. كل بند يحمل حالته ومعيار قبوله.
المبادئ الحاكمة مثبتة في `tests/hardening/test_h15_mission_boundary.py`
وخلاصتها: **استرجاع الترميز ≠ تصحيح لغوي**.

---

## 1) Producer Corpus — الأولوية القادمة

> 📣 **نقاش الجمهور ومساهمات العينات**: <https://github.com/bio-colab/arafix/issues/12>

### المفهوم

لا يكفي أن نقول «PDF». سلوك الاستخراج والإصلاح يتغير جذرياً بحسب
**مَن أنتج الملف وبماذا**. أي قياسٍ أو بوابةٍ لا تسجل هوية المنتج تقيس
شيئاً آخر — وقد ثبت ذلك داخلياً: الـPDF الواحد يعطي نصاً مختلفاً بين
`fitz.get_text()` والمسار الهندسي (`get_texttrace`) — موثق في
`benchmarks/wiki_eval/README.md`.

### الأدلة من مدونتنا المحلية نفسها (فحص 2026-08-24)

| العينة | producer | نسخة | الخطوط | ToUnicode |
|---|---|---|---|---|
| wiki_eval (مولّد) | `ReportLab PDF Library` | 1.3 | Type1 + TrueType مقصوص | جزئي |
| glyph fixture (PyMuPDF) | *(فارغ)* | 1.7 | Type0/Identity-H كامل | نعم |
| دستور العراق (واقعي) | `doPDF Ver 8.3` (**طابعة!**) | 1.5 | Type0 مقصوص SimplifiedArabic | نعم |
| file.pdf (واقعي) | `Skia/PDF m152 Google Docs` | 1.4 | Type0 مقصوص | نعم |

أربعُ عيناتٍ فقط → أربع بيئات إنتاج مختلفة. والحقول كلها قابلة للقراءة
آلياً اليوم عبر PyMuPDF (+ fontTools لجدول `name` عند وجوده).

### الفئات المستهدفة من المنتجين

Adobe InDesign · Microsoft Word · LaTeX/XeLaTeX · LibreOffice · ماسح
ضوئي (OCR-layer) · برامج النشر العربية القديمة · أرشيف حكومي ·
برامج تشغيل الطابعات (doPDF وأشباهها) · مصدّرات ويب (Google Docs/Skia).

### الحقول المعيارية لكل عينة (مسودة عقد `arafix.producer-sample.v1`)

```jsonc
{
  "sample_id": "sha256-prefix",
  "producer": "doPDF Ver 8.3 Build 931",
  "creator": "",
  "pdf_version": "1.5",
  "source_software_class": "print-driver | word | indesign | latex |
                            libreoffice | scanner-ocr | legacy-arabic |
                            gov-archive | web-export | unknown",
  "fonts": [
    {"name": "FNTSBS+SimplifiedArabic", "type": "Type0",
     "encoding": "Identity-H", "has_ToUnicode": true,
     "is_subset": true, "vendor": null}
  ],
  "extractor": {"name": "pymupdf", "version": "1.28.0",
                "path": "geometric-texttrace"},
  "symptoms_observed": ["reversed", "pf-forms", "empty", "..."],
  "license_note": "عينة عامة/مجرّدة — بلا وثائق سرية"
}
```

### المراحل

> **الحالة**: ‏✅ P0 وP1 منفذان (2026-08-24) —
> `scripts/harvest_producer_metadata.py` + اختباراته
> `tests/test_producer_harvest.py`

* **P0 — أداة الحصاد**: `scripts/harvest_producer_metadata.py` تفرغ كل
  الحقول أعلاه آلياً لأي PDF إلى JSON. ✅
* **P1 — مصنّف المصادر**: قواعد على producer/creator strings →
  `source_software_class` (قابل للتحديث؛ المجهول يبقى unknown ولا
  يُخمَّن) + بصمات بنائية مستقلة عن النصوص: نمط تسمية القصاصات
  (تسلسلي-سعري/ذهني/كامل) وأسلوب كتل ToUnicode. ✅
* **P2 — بناء المدونة**: استقبال مساهمات الجمهور (#12)
  + توليد داخلية لكل فئة نقدر نحاكيها (Word/LibreOffice/LaTeX متاحة
  محلياً للتوليد).
* **P3 — بوابات لكل فئة**: مصفوفة «سلوك متوقع» لكل منتج تُربط بمقاييس
  `docs/metrics.md` — انحراف فئةٍ عن صفّها = اختبار جديد.
* **P4 — الربط بالقياس**: المطلوب أن يسجل `arafix eval --scientific` حقول المنتج
  في التقارير حتى لا يعود أي رقمٍ بلا هوية منتجه.

### معايير القبول

1. أداة الحصاد تفرغ الحقول كاملة لعيناتنا الأربع الحالية.
2. عقد JSON موثق ومثبت باختبار مخطط.
3. ≥3 عينات مجتمعية حقيقية مصنفة قبل إغلاق P2.
4. صفر اعتماد جديد على المكتبة الأساسية (كلها أدوات benchmarks).

---

## 2) قرارات تنتظر قياساً إضافياً

| المسألة | الوضع الحالي | ما يحتاجه القرار |
|---|---|---|
| كثافة الأدلة | `confidence_mode="classic"` افتراضياً | مقارنة `density` على عينات محجوزة مع وصف معيار النجاح |
| الأسطر المختلطة | `rescue_mixed_lines=False` | قياس أثره منفرداً ومع `forward_flank_marks` على ملفات أخرى |
| الدليل المستمد من شكل الحرف | إدخال أدلة اختيارية عبر `GlyphEvidence` | عينات إضافية بخطوط مختلفة وإجابات مرجعية على مستوى الجليف |
| الإعدادات الافتراضية | [نتائج ملفين](docs/metrics.md) | تكرار المقارنة على منتجين ووثائق أخرى قبل تغيير أي قيمة |
| عرض المتصفح | عجلة مرفقة منفصلة عن ملفات المصدر | مقارنة العجلة بمصدر الإصدار وتحديثها عند إعداد الإصدار التالي |

## 3) ما يمكن التحقق منه الآن

- [تصدير Markdown والجداول ومقاطع الاسترجاع](docs/usage.md).
- [اختبارات المحركات وخرائط الخطوط](tests/test_boundary_roundtrip.py).
- [اختبارات أدوات القياس](tests/test_metric_boundaries.py).
- [القرارات والتدقيق](src/arafix/audit.py) و[التقييم السياقي](src/arafix/context.py).

## خارج النطاق

قراءة الصور ضوئياً، والتصحيح الإملائي العام، وتخمين حروف بلا دليل.
