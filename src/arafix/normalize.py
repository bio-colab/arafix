"""
الدرجة ١ — التطبيع: إعادة الحروف المطبوخة إلى أصولها.

لِمَ لا نكتفي بـ `unicodedata.normalize("NFKC", text)`؟

NFKC يحلّ المشكلة، نعم — ويحلّ معها عشرين مشكلةً لم تطلبها:
يقلب «①» إلى «1»، و«ﬁ» إلى «fi»، و«㎡» إلى «m2»، ويسوّي المسافات
غير الفاصلة. في نصٍّ أكاديمي فيه رموز رياضية أو مراجع لاتينية، هذا
تخريبٌ صامت.

فنحن نطبّع **نطاق الأشكال العربية وحده**، ونترك ما عداه كما هو.
التطبيع المُوجَّه أطول سطراً وأقصر أثراً، وهذا هو المطلوب.

الطبقات الثلاث في هذا الملف مستقلة، وكلٌّ منها مفتاح في `NormalizeConfig`:

  1. fold_presentation_forms — إلزامية عملياً
  2. strip_tatweel          — مستحبّة
  3. strip_diacritics       — اختيارية، ومطفأة افتراضاً (تفقد المعنى)
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .types import Diagnosis, RepairResult, Stage
from .unicode_tables import (
    DEFERRED_PF_TO_BASE,
    PF_JOINING_FORM,
    PF_TO_BASE,
    SIMPLE_PF_TO_BASE,
    TATWEEL,
    ZWJ,
    ZWNJ,
    JoiningForm,
    has_presentation_form,
    is_arabic_diacritic,
    is_presentation_form,
    replace_surrogates,
)

__all__ = [
    "NormalizeConfig",
    "fold_presentation_forms",
    "fold_presentation_punctuation",
    "fold_simple_forms",
    "fold_pdf_homoglyphs",
    "expand_deferred_forms",
    "expand_ligatures",
    "strip_tatweel_among_presentation_forms",
    "separate_fused_presentation_forms",
    "normalize_text",
]


@dataclass
class NormalizeConfig:
    """مفاتيح التطبيع. كل مفتاح طبقة مستقلة يمكن إطفاؤها وحدها."""

    fold_presentation_forms: bool = True
    strip_tatweel: bool = True
    strip_zero_width: bool = True

    #: توحيد أشكال الألف (أ إ آ ا) — يعين البحث، ويفقد الدقة الإملائية.
    #: مطفأ افتراضاً: مهمّة المكتبة **استرجاع** النص لا تعديله.
    unify_alef: bool = False

    #: توحيد التاء المربوطة بالهاء والألف المقصورة بالياء — نفس التحفّظ.
    unify_taa_marbuta: bool = False
    unify_alef_maqsura: bool = False

    #: طيّ محارف PDF الهجينة الشائعة في خطوط عربية (ی/ھ → ي/ه).
    #: مفعّل افتراضاً: استرجاع عربي قياسي من ToUnicode رديء؛ أطفئه للنصّ الفارسي.
    fold_pdf_homoglyphs: bool = True

    #: حذف التشكيل. لا تفعّله إلا إن كنت تعرف لماذا.
    strip_diacritics: bool = False

    #: تطبيع المؤجَّل (ﻻ → لا، وU+FE79 → ُ). صحيحٌ لنصٍّ مستقرّ الترتيب.
    #: يطفئه الأنبوب **مؤقتاً** في تمريرته الأولى ليُبقي الرباط ذرّةً
    #: حتى تفرغ الدرجة ٢، ثم يشعله في تمريرةٍ ثانية. انظر pipeline.py.
    expand_ligatures: bool = True

    #: قبل طيّ الأشكال الرسومية: احذف الكشيدة الملاصقة لمحارف PF.
    #: يمنع تشويه سلاسل مثل ``ـﻪـﻠـﻟا`` → «الله» بدل «لله».
    #: لا يمسّ كشيدةً وسط حروف اسمية عادية (تبقى لـ ``strip_tatweel``).
    strip_tatweel_in_pf_runs: bool = True

    #: فصل الكلمات الملتصقة الناتجة عن أشكال العرض الختامية المفتقرة لمسافة (0x20).
    separate_fused_forms: bool = True

    #: تطبيع NFC ختامي لضمّ المحارف المركّبة.
    apply_nfc: bool = True


_ALEF_VARIANTS = "أإآٱ"


def _build_presentation_punctuation_table() -> dict[int, str]:
    """Build a narrow NFKC map for punctuation presentation forms only."""
    table: dict[int, str] = {}
    for codepoint in range(0xFE10, 0xFE6C):
        char = chr(codepoint)
        if not unicodedata.category(char).startswith("P"):
            continue
        normalized = unicodedata.normalize("NFKC", char)
        if normalized != char:
            table[codepoint] = normalized
    return table


_PRESENTATION_PUNCTUATION_TABLE = _build_presentation_punctuation_table()
_PRESENTATION_PUNCT_RE = re.compile(r"[\uFE10-\uFE6B]")
_ZERO_WIDTH = (ZWJ, ZWNJ, "\u200b", "\u200e", "\u200f", "\ufeff")

# PDF fonts often map Arabic yeh/heh to Farsi / Doachashmee codepoints.
_PDF_HOMOGLYPH_TABLE = str.maketrans(
    {
        "\u06cc": "\u064a",  # ARABIC LETTER FARSI YEH → YEH
        "\u06cd": "\u064a",  # YEH WITH TAIL → YEH
        "\u06be": "\u0647",  # HEH DOACHASHMEE → HEH
        "\u06c1": "\u0647",  # HEH GOAL → HEH
        "\u06c2": "\u0647",  # HEH GOAL WITH HAMZA → HEH
        "\u06c0": "\u0629",  # HEH WITH YEH ABOVE → TEH MARBUTA (ۀ ← ة)
        "\u06d5": "\u0647",  # AE → HEH (ە ← ه)
        "\u06a9": "\u0643",  # KEHEH → KAF
        "\u06c3": "\u0629",  # TEH MARBUTA GOAL → TEH MARBUTA
    }
)
_PDF_HOMOGLYPH_RE = re.compile(r"[\u06A9\u06BE\u06C0-\u06C3\u06CC\u06CD\u06D5]")


def fold_presentation_punctuation(text: str) -> str:
    """Fold only Unicode punctuation presentation forms to base marks."""
    if not text or not _PRESENTATION_PUNCT_RE.search(text):
        return text
    return text.translate(_PRESENTATION_PUNCTUATION_TABLE)


def fold_pdf_homoglyphs(text: str) -> str:
    """
    Fold PDF/font lookalikes to standard Arabic letters.

    Word and many CJK-oriented fonts encode Arabic yeh/heh as Farsi Yeh
    (U+06CC) and Heh Doachashmee (U+06BE). Readers see the right shapes;
    string equality, search, and CER do not.

    >>> fold_pdf_homoglyphs("ایران")
    'ايران'
    >>> fold_pdf_homoglyphs("ھل")
    'هل'
    """
    if not text or not _PDF_HOMOGLYPH_RE.search(text):
        return text
    return text.translate(_PDF_HOMOGLYPH_TABLE)


_SIMPLE_TABLE = {ord(k): v for k, v in SIMPLE_PF_TO_BASE.items()}
_DEFERRED_TABLE = {ord(k): v for k, v in DEFERRED_PF_TO_BASE.items()}
_ALL_TABLE = {**_SIMPLE_TABLE, **_DEFERRED_TABLE}


def strip_tatweel_among_presentation_forms(text: str) -> str:
    """
    تحذف الكشيدة (U+0640) إن لاصقت شكلاً رسومياً (Presentation Form).

    الكشيدة وسط سلسلة PF تكسر تجاور الجليفات قبل الطيّ، فتنتج أشكالاً
    اسمية خاطئة بعد العكس (مثل «الحمد الله» بدل «الحمد لله»).

    >>> strip_tatweel_among_presentation_forms("\u0640\ufeea\u0640\ufee0")
    '\ufeea\ufee0'

    كشيدة بين حروف اسمية عادية تُترك هنا (تُعالَج لاحقاً بـ strip_tatweel)::

        "مـر" تبقى "مـر"
    """
    if not text or TATWEEL not in text or not has_presentation_form(text):
        return text
    out: list[str] = []
    n = len(text)
    for i, ch in enumerate(text):
        if ch == TATWEEL:
            prev = text[i - 1] if i > 0 else ""
            nxt = text[i + 1] if i + 1 < n else ""
            if (prev and is_presentation_form(prev)) or (
                nxt and is_presentation_form(nxt)
            ):
                continue
        out.append(ch)
    return "".join(out)


_DUAL_JOINING_BASES = frozenset("بتثجحخسشصضطظعغفقكلمنهي")
_PF_TA_MARBUTA = frozenset({"\ufe93", "\ufe94"})
_WS_SPLIT_RE = re.compile(r"(\s+)")


def _is_visual_pf_token(chars: list[str]) -> bool:
    forms = [
        PF_JOINING_FORM.get(c, JoiningForm.UNKNOWN)
        for c in chars
        if PF_JOINING_FORM.get(c, JoiningForm.UNKNOWN) is not JoiningForm.UNKNOWN
        and unicodedata.category(PF_TO_BASE.get(c, c)[:1] or " ") != "Mn"
    ]
    if not forms:
        return False
    if forms[0] is JoiningForm.FINAL or forms[-1] is JoiningForm.INITIAL:
        return True
    fwd_ok = sum(
        (a in (JoiningForm.INITIAL, JoiningForm.MEDIAL))
        == (b in (JoiningForm.MEDIAL, JoiningForm.FINAL))
        for a, b in zip(forms, forms[1:])
    )
    rev_ok = sum(
        (a in (JoiningForm.MEDIAL, JoiningForm.FINAL))
        == (b in (JoiningForm.INITIAL, JoiningForm.MEDIAL))
        for a, b in zip(forms, forms[1:])
    )
    return rev_ok > fwd_ok


def separate_fused_presentation_forms(text: str) -> str:
    """
    يفصل حدود الكلمات الملتصقة الناتجة عن أشكال العرض الختامية في ملفات PDF.

    كثير من مصدّرات PDF تعتمد على الفراغ البصري للجليف الختامي وتسقط مسافة
    الفصل (0x20). في العربية، الحروف ثنائية الاتصال إذا وردت في شكلها
    الختامي (JoiningForm.FINAL)، أو التاء المربوطة، يستحيل صرفياً ولغوياً
    أن يتلوها حرف في نفس الكلمة.
    """
    if not text or not has_presentation_form(text):
        return text

    tokens = _WS_SPLIT_RE.split(text)
    out_tokens: list[str] = []

    for token in tokens:
        if not token or token.isspace() or not has_presentation_form(token):
            out_tokens.append(token)
            continue

        chars = list(token)
        n = len(chars)
        is_visual = _is_visual_pf_token(chars)

        w_out: list[str] = []
        i = 0
        while i < n:
            c = chars[i]
            w_out.append(c)
            base_c = PF_TO_BASE.get(c, c)
            form = PF_JOINING_FORM.get(c, JoiningForm.UNKNOWN)

            if is_visual:
                is_boundary = form in (JoiningForm.INITIAL, JoiningForm.ISOLATED)
            else:
                is_boundary = (
                    c in _PF_TA_MARBUTA
                    or (form == JoiningForm.FINAL and base_c in _DUAL_JOINING_BASES)
                )

            if is_boundary and i + 1 < n:
                j = i + 1
                while j < n and unicodedata.category(chars[j]) == "Mn":
                    w_out.append(chars[j])
                    j += 1
                if j < n:
                    next_c = chars[j]
                    next_base = PF_TO_BASE.get(next_c, next_c)
                    next_form = PF_JOINING_FORM.get(next_c, JoiningForm.UNKNOWN)

                    if is_visual:
                        valid_next = (
                            next_c in _PF_TA_MARBUTA
                            or (next_form == JoiningForm.FINAL and next_base in _DUAL_JOINING_BASES)
                        )
                    else:
                        valid_next = (
                            next_form in (JoiningForm.INITIAL, JoiningForm.ISOLATED)
                            and bool(next_base)
                            and unicodedata.category(next_base[0]).startswith("L")
                            and next_c not in ' \t\r\n،.؛:!?()[]"«»'
                        )

                    if valid_next:
                        w_out.append(" ")
                i = j - 1
            i += 1
        out_tokens.append("".join(w_out))

    return "".join(out_tokens)


def fold_simple_forms(
    text: str,
    *,
    strip_pf_tatweel: bool = True,
    separate_fused_forms: bool = True,
) -> str:
    """
    يطبّع الأشكال **المفردة** وحدها، ويترك الرباطات ذرّاتٍ لا تُشقّ.

    هذه هي التمريرة التي تسبق إصلاح الاتجاه. تكفي لفتح عين الدرجة ٢
    (فالتاء المربوطة شكلٌ مفرد يظهر بعدها)، ولا تسلّمها سكيناً.

    >>> fold_simple_forms("\ufee3\ufeae\ufea3\ufe92\ufe8e")
    'مرحبا'

    والرباط يبقى كما هو — وهذا هو المقصود بالضبط:

    >>> fold_simple_forms("\ufefb") == "\ufefb"
    True
    """
    if not text or not has_presentation_form(text):
        return text
    if strip_pf_tatweel:
        text = strip_tatweel_among_presentation_forms(text)
    if separate_fused_forms:
        text = separate_fused_presentation_forms(text)
    return text.translate(_SIMPLE_TABLE)


def expand_deferred_forms(text: str) -> str:
    """
    يطبّع ما أُجِّل: الرباطات وأشكال التشكيل الفاصلة.

    **لا تنادها قبل استقرار الترتيب** — فهذه بعينها هي الأشكال التي
    يغيّر تطبيعُها بنيةَ العنقود، فيقلب العكسُ ما فكّكناه.

    >>> expand_deferred_forms("\ufefb")
    'لا'
    >>> expand_deferred_forms("\ufef5")
    'لآ'
    >>> expand_deferred_forms("\ufe79")   # ضمّةٌ فاصلة ← علامةٌ لاصقة
    'ُ'
    """
    if not text or not has_presentation_form(text):
        return text
    return text.translate(_DEFERRED_TABLE)


#: اسمٌ قديم أُبقي للتوافق. المظلّة أوسع من الرباطات، فالاسم الأدقّ أعلاه.
expand_ligatures = expand_deferred_forms


def fold_presentation_forms(
    text: str,
    *,
    strip_pf_tatweel: bool = True,
    separate_fused_forms: bool = True,
) -> str:
    """
    يطبّع كل الأشكال — المفردة والرباطات معاً.

    آمنةٌ للنصّ المستقرّ الترتيب فقط. إن كان نصّك بصريّ الترتيب، فهذه
    الدالة **تُعطِبه**: تفكّ «ﻻ» إلى «لا» ثم يعكسها العكسُ إلى «ال».
    استعمل `repair_text()` وهي تتولّى التوقيت عنك.

    >>> fold_presentation_forms("\ufee3\ufeae\ufea3\ufe92\ufe8e")
    'مرحبا'
    >>> fold_presentation_forms("\ufefb")
    'لا'
    """
    if not text or not has_presentation_form(text):
        return text
    if strip_pf_tatweel:
        text = strip_tatweel_among_presentation_forms(text)
    if separate_fused_forms:
        text = separate_fused_presentation_forms(text)
    return text.translate(_ALL_TABLE)


def normalize_text(text: str, config: NormalizeConfig | None = None) -> str:
    """يطبّق طبقات التطبيع المفعّلة بالترتيب. دالة نقيّة بلا آثار جانبية."""
    cfg = config or NormalizeConfig()
    out = replace_surrogates(text)

    if cfg.fold_presentation_forms:
        out = fold_simple_forms(
            out,
            strip_pf_tatweel=cfg.strip_tatweel_in_pf_runs,
            separate_fused_forms=cfg.separate_fused_forms,
        )
        out = fold_presentation_punctuation(out)
        if cfg.expand_ligatures:
            out = expand_deferred_forms(out)

    if cfg.strip_tatweel and TATWEEL in out:
        out = out.replace(TATWEEL, "")

    if cfg.strip_zero_width:
        for ch in _ZERO_WIDTH:
            if ch in out:
                out = out.replace(ch, "")

    if cfg.strip_diacritics:
        out = "".join(c for c in out if not is_arabic_diacritic(c))

    if cfg.unify_alef:
        for v in _ALEF_VARIANTS:
            if v in out:
                out = out.replace(v, "ا")
    if cfg.unify_taa_marbuta and "ة" in out:
        out = out.replace("ة", "ه")
    if cfg.unify_alef_maqsura and "ى" in out:
        out = out.replace("ى", "ي")

    if cfg.fold_pdf_homoglyphs:
        out = fold_pdf_homoglyphs(out)

    if cfg.apply_nfc:
        out = unicodedata.normalize("NFC", out)

    return out


def normalize_result(text: str, config: NormalizeConfig | None = None) -> RepairResult:
    """غلافٌ يُرجع `RepairResult` بدل نصٍّ عارٍ — للاستعمال داخل الأنبوب."""
    import sys

    diag_mod = sys.modules.get("arafix.diagnose")
    diag_fn = getattr(diag_mod, "diagnose", None) if diag_mod else None
    diag = diag_fn(text) if diag_fn else Diagnosis(defects=[])

    out = normalize_text(text, config)
    return RepairResult(
        text=out,
        original=text,
        diagnosis=diag,
        stages_applied=[Stage.NORMALIZE],
        confidence=1.0,
        notes=["تطبيع موجَّه لنطاق الأشكال العربية وحده (لا NFKC عام)"],
    )
