"""
القياس — CER و WER في مقابل حقيقةٍ مرجعية.

**لِمَ هذه الوحدة موجودة أصلاً؟**

لأن قولنا «٠ إخفاق من ١٢» كان مقيساً على ملفاتٍ ولّدناها بأنفسنا. وهذا
يقارب الاختبار الدائريّ: أثبتنا أن مولّدنا معكوسُ مصلِحنا، لا أن مصلِحنا
يطابق الواقع. والمقارنةُ بمشاريع أخرى في هذا الباب (وكلُّها تحمل هراوةَ
`evaluate`) كشفت الثغرة: **رقمٌ على ملفاتك أنت، أصدقُ من كل شهاداتنا.**

فهذه الوحدة لا تُصلح شيئاً — تقيس فقط. وهي عمداً:

  * **بلا تبعيّات** — لا `jiwer` ولا `Levenshtein`. تعمل في أيّ بيئة.
  * **تقارن المسارات** — لا تسألك أيّ محرّك أفضل لملفاتك، بل تقيسه.
  * **تُطبِّع قبل المقارنة** — بخياراتٍ مصرَّحة، فلا تُخفي فرقاً وراء تسوية.

الاستعمال:

    arafix eval thesis.pdf --truth thesis.txt --compare
"""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import zip_longest
from typing import TYPE_CHECKING

from .normalize import NormalizeConfig, normalize_text

if TYPE_CHECKING:
    from .scientific import ScientificReport

__all__ = [
    "EditDistance",
    "levenshtein_reference",
    "EvalConfig",
    "EvalReport",
    "levenshtein",
    "cer",
    "cer_letters_only",
    "wer",
    "evaluate_text",
    "evaluate_pdf",
    "compare_extractors",
]


_WS = re.compile(r"\s+")


@dataclass
class EvalConfig:
    """
    ما الذي نتسامح فيه قبل أن نعدّ الخطأ خطأً.

    كلُّ مفتاحٍ هنا **يُخفي** فرقاً، فكلٌّ منها مطفأ إلا ما لا غنى عنه.
    من يقيس بعد تسويةِ كل شيء يقيس تسويتَه لا مكتبتَه.
    """

    #: توحيد المسافات المتتالية. لا غنى عنه: تباعدُ PDF ليس معنى.
    collapse_whitespace: bool = True

    #: تجاهل التشكيل. يرفع الدرجة كذباً إن كان مرجعُك مشكولاً.
    ignore_diacritics: bool = False

    #: توحيد صور الألف والتاء المربوطة والألف المقصورة.
    ignore_orthographic_variants: bool = False

    #: تجاهل الترقيم. **لا تفعّله لتقييم هذه المكتبة**: المحايدات أهشُّ
    #: ما فيها، وإخفاؤها يمحو أصدق ما يقيسه هذا الاختبار.
    ignore_punctuation: bool = False

    #: تضمين تدقيق الطبقة العلمية (MCS, DBR, BFE, SHDR) في التقرير.
    include_scientific: bool = False


@dataclass
class EditDistance:
    """طول المرجع ومسافة التحرير. إذا كان الطول صفراً فالمعدل صفر والدقة صفر عند وجود إدراجات."""

    distance: int
    length: int

    @property
    def rate(self) -> float:
        return self.distance / self.length if self.length else 0.0

    @property
    def accuracy(self) -> float:
        if self.length == 0 and self.distance:
            return 0.0
        return max(0.0, 1.0 - self.rate)


def _trim_common(a: list, b: list) -> tuple[list, list]:
    """
    يقتطع البادئة واللاحقة المشتركتين — فهما لا تُسهمان في المسافة.

    مجّانيّ (O(n) مقارنات) وقاطع الأثر في حالتنا: نحن نقيس مُستخرَجاً
    جيّداً في مقابل مرجعه، فأكثرُهما متطابق.
    """
    i, n = 0, min(len(a), len(b))
    while i < n and a[i] == b[i]:
        i += 1
    a, b = a[i:], b[i:]
    j = 0
    n = min(len(a), len(b))
    while j < n and a[len(a) - 1 - j] == b[len(b) - 1 - j]:
        j += 1
    return (a[: len(a) - j], b[: len(b) - j]) if j else (a, b)


def _myers(a: list, b: list) -> int:
    """
    خوارزمية مايرز الشعاعية-البِتّية (1999) — مسافةٌ مضبوطة في O(n·⌈m/w⌉).

    الفكرة: تُمثَّل حالةُ عمودٍ كاملٍ من المصفوفة بأعدادٍ صحيحة، ويُحسب
    العمود التالي بعملياتٍ بِتّية عليها — لا بحلقةٍ على خلاياه.

    يستخدم التنفيذ أعداد بايثون الصحيحة لحفظ متجهات البتات. تزداد كلفة
    العملية على العدد الكبير مع عرض النمط. لذلك نستخدم التسلسل الأقصر
    نمطاً، ونقارن المسافة بالتنفيذ المرجعي في الاختبارات.
    """
    m = len(a)
    if m == 0:
        return len(b)
    mask = (1 << m) - 1

    peq: dict = {}
    for i, ch in enumerate(a):
        peq[ch] = peq.get(ch, 0) | (1 << i)

    vp, vn, score = mask, 0, m
    last = 1 << (m - 1)
    get = peq.get
    for ch in b:
        eq = get(ch, 0)
        xv = eq | vn
        xh = ((((eq & vp) + vp) & mask) ^ vp) | eq
        hp = vn | (mask & ~(xh | vp))
        hn = vp & xh
        if hp & last:
            score += 1
        elif hn & last:
            score -= 1
        hp = ((hp << 1) | 1) & mask
        hn = (hn << 1) & mask
        vp = hn | (mask & ~(xv | hp))
        vn = hp & xv
    return score


def levenshtein(a: list, b: list) -> int:
    """
    يحسب مسافة ليفنشتاين بكلفة واحدة للإدراج والحذف والاستبدال.
    يحذف البادئة واللاحقة المشتركتين ثم يطبّق خوارزمية مايرز البتّية
    مستخدماً التسلسل الأقصر نمطاً. يجب أن تقبل عناصر التسلسل التجزئة.

    >>> levenshtein(list("المجلات"), list("المجالت"))
    2
    >>> levenshtein(list("كتاب"), list("كتاب"))
    0
    >>> levenshtein([], list("نص"))
    2
    """
    if a == b:
        return 0
    a, b = _trim_common(a, b)
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) < len(b):
        a, b = b, a

    return _myers(b, a)  # النمطُ هو الأقصر: عددٌ أصغر فعملياتٌ أرخص


def levenshtein_reference(a: list, b: list) -> int:
    """
    تنفيذ مرجعي بالبرمجة الديناميكية للتحقق من نتائج مايرز.
    يحسب كل خلايا المصفوفة لكنه يحتفظ بالصف السابق والحالي فقط.
    """
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _prepare(text: str, cfg: EvalConfig) -> str:
    out = text
    if cfg.ignore_diacritics or cfg.ignore_orthographic_variants:
        out = normalize_text(
            out,
            NormalizeConfig(
                fold_presentation_forms=False,
                strip_tatweel=False,
                strip_zero_width=False,
                fold_pdf_homoglyphs=False,
                apply_nfc=False,
                strip_diacritics=cfg.ignore_diacritics,
                unify_alef=cfg.ignore_orthographic_variants,
                unify_taa_marbuta=cfg.ignore_orthographic_variants,
                unify_alef_maqsura=cfg.ignore_orthographic_variants,
            ),
        )
    if cfg.ignore_punctuation:
        out = "".join(ch for ch in out if not unicodedata.category(ch).startswith("P"))
    if cfg.collapse_whitespace:
        out = _WS.sub(" ", out).strip()
    return out


def _edits(ref: list, hyp: list) -> EditDistance:
    return EditDistance(levenshtein(ref, hyp), len(ref))


def cer(reference: str, hypothesis: str, config: EvalConfig | None = None) -> EditDistance:
    """معدّل خطأ المحارف."""
    cfg = config or EvalConfig()
    ref, hyp = _prepare(reference, cfg), _prepare(hypothesis, cfg)
    return _edits(list(ref), list(hyp))


def cer_letters_only(reference: str, hypothesis: str) -> EditDistance:
    """معدل خطأ الحروف وحدها دون مسافات أو ترقيم أو أرقام."""
    clean_ref = "".join(
        c
        for c in reference
        if "\u0600" <= c <= "\u06FF" and unicodedata.category(c).startswith("L")
    )
    clean_hyp = "".join(
        c
        for c in hypothesis
        if "\u0600" <= c <= "\u06FF" and unicodedata.category(c).startswith("L")
    )
    return _edits(list(clean_ref), list(clean_hyp))


def wer(reference: str, hypothesis: str, config: EvalConfig | None = None) -> EditDistance:
    """
    معدّل خطأ الكلمات.

    أقسى من CER وأصدق لهذه المكتبة: كلمةٌ انقلب فيها حرفان («المجالت»)
    تكلّف ٢/٧ في CER وتكلّف كلمةً كاملة في WER. ونحن نُخطئ في الكلمات
    لا في الحروف، فليكن القياس حيث الخطأ.
    """
    cfg = config or EvalConfig()
    ref = _prepare(reference, cfg).split()
    hyp = _prepare(hypothesis, cfg).split()
    return _edits(ref, hyp)


@dataclass
class EvalReport:
    """حصيلة قياسٍ واحد."""

    label: str
    cer: EditDistance
    wer: EditDistance
    cer_letters: EditDistance = field(default_factory=lambda: EditDistance(0, 0))
    ref_chars: int = 0
    hyp_chars: int = 0
    worst_lines: list[tuple[int, str, str]] = field(default_factory=list)
    scientific: ScientificReport | None = None

    @property
    def word_accuracy(self) -> float:
        return self.wer.accuracy

    def __str__(self) -> str:  # pragma: no cover - عرض
        base = (
            f"{self.label:22s} CER {self.cer.rate:6.2%}  (حروف {self.cer_letters.rate:6.2%})  "
            f"WER {self.wer.rate:6.2%}  (دقة كلمات {self.word_accuracy:6.2%})"
        )
        if self.scientific is not None:
            base += f"\n{self.scientific}"
        return base


def evaluate_text(
    reference: str,
    hypothesis: str,
    label: str = "نصّ",
    config: EvalConfig | None = None,
    worst: int = 3,
) -> EvalReport:
    """
    يقيس نصّاً مقابل مرجعه، ويسرد أسوأ سطوره.

    تُحاذى الأسطر بعد التحضير. يبدأ رقم السطر من واحد في المرجع، أو في
    الناتج عند الإدراج. يتجاوز worst=0 تحليل الأسطر ويحافظ على مقاييس النص.
    """
    cfg = config or EvalConfig()
    ref, hyp = _prepare(reference, cfg), _prepare(hypothesis, cfg)
    ref_words, hyp_words = ref.split(), hyp.split()
    rep = EvalReport(
        label=label,
        cer=_edits(list(ref), list(hyp)),
        wer=_edits(ref_words, hyp_words),
        cer_letters=cer_letters_only(reference, hypothesis),
        ref_chars=len(reference),
        hyp_chars=len(hypothesis),
    )

    if cfg.include_scientific:
        from .scientific import scientific_audit

        rep.scientific = scientific_audit(reference, hypothesis, label=label)

    if worst <= 0 or ref == hyp:
        return rep

    def lines(text: str) -> list[tuple[int, str, str]]:
        return [
            (number, raw, prepared)
            for number, raw in enumerate(text.splitlines(), 1)
            if (prepared := _prepare(raw, cfg))
        ]

    left, right = lines(reference), lines(hypothesis)
    matcher = SequenceMatcher(None, [x[2] for x in left], [x[2] for x in right], autojunk=False)
    scored = []
    for tag, i, end_i, j, end_j in matcher.get_opcodes():
        if tag == "equal":
            continue
        for a, b in zip_longest(left[i:end_i], right[j:end_j], fillvalue=(0, "", "")):
            # Insertions use the hypothesis line number. Others use the reference.
            distance = levenshtein(list(a[2]), list(b[2]))
            rate = distance / len(a[2]) if a[2] else 1.0
            scored.append((rate, a[0] or b[0], a[1], b[1]))
    scored.sort(key=lambda row: -row[0])
    rep.worst_lines = [(i, r, h) for _, i, r, h in scored[:worst]]
    return rep


def evaluate_pdf(
    pdf_path: str,
    truth_path: str,
    extractor: str = "auto",
    config: EvalConfig | None = None,
) -> EvalReport:
    """يستخرج ملفاً ويقيسه مقابل حقيقةٍ مرجعية نصّية."""
    from .pipeline import PipelineConfig, extract_pdf

    # utf-8-sig: ملفات الحقيقة المحفوظة بترميز Notepad القديم تحمل BOMاً
    # يُحسب وإلا خطأً في الحرف الأول ويضخّم CER بلا سبب.
    with open(truth_path, encoding="utf-8-sig") as fh:
        truth = fh.read()
    doc = extract_pdf(pdf_path, PipelineConfig(extractor=extractor))
    return evaluate_text(truth, doc.text, label=extractor, config=config)


def compare_extractors(
    pdf_path: str,
    truth_path: str,
    config: EvalConfig | None = None,
) -> list[EvalReport]:
    """
    يقيس كل المسارات المتاحة على **ملفك أنت**، ويرتّبها.

    هذه هي الدالة التي تهمّك حقاً. نحن قسنا على ملفاتٍ ولّدناها، وملفاتُك
    أقذر دائماً. فلا تصدّق أرقامنا — أَجرِ القياس.
    """
    from .extractors import REGISTRY, PyMuPDFExtractor, register

    if "mupdf-bidi" not in REGISTRY:

        @register
        class _MuPDFBidi(PyMuPDFExtractor):
            """مسار المقارنة: نثق ببِدي MuPDF بدل قراءتنا الهندسية."""

            name = "mupdf-bidi"

            def __init__(self) -> None:
                super().__init__(bidi="mupdf")

    reports = []
    for name, cls in REGISTRY.items():
        if not cls.available():
            continue
        try:
            reports.append(evaluate_pdf(pdf_path, truth_path, name, config))
        except Exception as exc:  # pragma: no cover - دفاعيّ
            # stderr لا stdout: تقارير القياس تُحلَّل آلياً من المخرج القياسي.
            print(f"تعذّر قياس {name}: {exc}", file=sys.stderr)
    reports.sort(key=lambda r: r.cer.rate)
    return reports
