"""
الدرجة ٢ — الاتجاه: من الترتيب البصري إلى الترتيب المنطقي.

المسألة بدقّة: بعض مُصدِّرات PDF تخزّن الجليفات بترتيب رسمها على
الشاشة (يساراً فيميناً)، لا بترتيب قراءتها. فحين تقرأ الأداة الملف
تسلسلياً تحصل على «مرحبا» مكتوبةً «ابحرم».

الخطأ الشائع في العلاج: `text[::-1]`.

لِمَ هو خطأ؟ لأن الأرقام والمقاطع اللاتينية **لم تُعكس** أصلاً؛ فهي
LTR في نصٍّ بصريّ كما هي LTR في نصٍّ منطقيّ. فعكس السطر كلّه يصلح
العربية ويفسد «2024» فتصير «4202»، ويفسد «GDP» فتصير «PDG».

فالعلاج الصحيح:

  1. اعكس السطر (عناقيد grapheme).
  2. استعد جزر LTR بذكاء: عكس تقليدي ما لم تكن الجزيرة أصلاً سليمة
     (مبالغ/عملات بعد عكس codepoint كامل).
  3. اعكس المحارف المرآتية: ( ↔ ) و [ ↔ ] …
  4. أصلح أقواس المبالغ المنقلبة، ونطاقات الصفحات، وترقيم الجملة.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from .unicode_tables import replace_surrogates

__all__ = [
    "ReorderConfig",
    "reverse_visual_line",
    "fix_order",
    "MIRROR_PAIRS",
    "grapheme_clusters",
    "order_combining_marks",
    "normalize_page_ranges",
    "relocate_sentence_punctuation",
    "repair_inverted_ltr_parens",
]


#: المحارف التي يقلب العكس دلالتها فتجب مرآتها.
MIRROR_PAIRS = {
    "(": ")", ")": "(",
    "[": "]", "]": "[",
    "{": "}", "}": "{",
    "<": ">", ">": "<",
}
_MIRROR_TABLE = str.maketrans(MIRROR_PAIRS)
_MIRROR_CHARS_RE = re.compile(r"[()\[\]{}<>]")

#: LTR atom + continuers (digits, Latin, hyphen/slash inside dates & codes, URL params).
_LTR_ATOM = r"[0-9\u0660-\u0669\u06F0-\u06F9A-Za-z\u00C0-\u024F]"
_LTR_CONT = (
    r"[0-9\u0660-\u0669\u06F0-\u06F9A-Za-z\u00C0-\u024F"
    r".,:/\\\\\-+%@°'\u2019_\u2013\u2014?=&~#]"
)
#: Currency/percent/signs often sit on the edge of a number; after reverse they
#: land on the wrong side unless the island includes them (``3.5%`` ↔ ``%5.3``).
_LTR_EDGE = r"[%#$€£+]"
#: Island: optional edge marks + LTR tokens separated by spaces
#: (``M/V Ever Lovely``, ``13-7``, ``GDP_2024``, ``3.5%``).
# Edge repetition is bounded: an unbounded greedy EDGE* that fails to find an
# atom backtracks mark-by-mark at every scan position (quadratic on long runs
# of %/$/+). Real currency/percent stacks never exceed a few marks.
_EDGE_REPS = r"{0,8}"
_LTR_RUN = re.compile(
    rf"{_LTR_EDGE}{_EDGE_REPS}{_LTR_ATOM}{_LTR_CONT}*"
    rf"(?:[ \t]+{_LTR_EDGE}{_EDGE_REPS}{_LTR_ATOM}{_LTR_CONT}*)*"
    rf"{_LTR_EDGE}{_EDGE_REPS}"
)
_HAS_LTR_ATOM_RE = re.compile(_LTR_ATOM)

#: فرق الدرجة الذي يبرّر الإبقاء على الجزيرة بدل إعادة عكسها التقليدية.
_LTR_SCORE_MARGIN = 2.0

# A solid LTR block is restored after the Arabic grapheme sequence has been
# reversed.  It must not be reversed a second time by the heuristic scorer.
# Keep these patterns intentionally ASCII/number-focused: they are not a
# language model and must never rewrite Arabic text.
_LTR_DIGIT_CHARS = r"0-9\u0660-\u0669\u06F0-\u06F9"
_LTR_DIGIT = rf"[{_LTR_DIGIT_CHARS}]"
_SOLID_DATE = re.compile(
    rf"^{_LTR_DIGIT}{{1,4}}[-–—]{_LTR_DIGIT}{{1,2}}[-–—]{_LTR_DIGIT}{{1,4}}$"
)
_SOLID_RANGE = re.compile(
    rf"^{_LTR_DIGIT}{{1,4}}[-–—]{_LTR_DIGIT}{{1,4}}$"
)
_SOLID_CHAIN_RANGE = re.compile(
    rf"^{_LTR_DIGIT}+(?:[-–—]{_LTR_DIGIT}+){{2,}}$"
)
_SOLID_PHONE = re.compile(
    rf"^\+?{_LTR_DIGIT}(?:[{_LTR_DIGIT_CHARS} ()-]){{5,}}{_LTR_DIGIT}$"
)
_SOLID_VERSION = re.compile(
    r"^(?:[A-Za-z]+-)?v?[0-9]+(?:\.[0-9]+){1,5}(?:-[A-Za-z0-9]+(?:\.[A-Za-z0-9]+){0,4})?$"
    r"|^[A-Za-z]+-v?[0-9]+(?:\.[0-9]+){1,5}(?:-[A-Za-z0-9.]+){0,4}$"
)
_SOLID_EMAIL = re.compile(
    r"^[A-Za-z0-9._%\x2B-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
)
_SOLID_TIME = re.compile(r"^\d{1,2}:\d{2}$")
_SOLID_PERCENT = re.compile(r"^(?:%\d+(?:\.\d+)?|\d+(?:\.\d+)?%)$")
_SOLID_HYBRID = re.compile(
    r"^(?=.*[A-Za-z])[0-9A-Za-z][0-9A-Za-z._/@\x25\x2B-]*"
    r"(?:[ \t]+[0-9A-Za-z][0-9A-Za-z._/@\x25\x2B-]*){1,8}$"
    r"|^(?=.*[A-Za-z])(?=.*[0-9])[0-9A-Za-z][0-9A-Za-z._/@\x25\x2B-]*$"
    r"|^(?=.*[A-Za-z])(?=.*[/_@\x2B-])[0-9A-Za-z][0-9A-Za-z._/@\x25\x2B-]*$"
)
_SOLID_URL = re.compile(
    r"^(?:https?|ftp)://[^\s()<>]+(?:\([^\s()<>]+\)|[^\s`!()\[\]{};:'\".,<>?«»“”‘’])?$"
    r"|^www\.[A-Za-z0-9.-]+\.[A-Za-z]{2,}[^\s()<>]*$",
    re.IGNORECASE,
)

# Precompiled regexes for _ltr_wellformed_score and mirror_brackets
_SUSPICIOUS_LEADING_ZERO_RE = re.compile(r"(?:^|[^0-9.])0\d")
_THOUSANDS_GROUP_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_DECIMAL_CENTS_RE = re.compile(r"\d+\.\d{2}\b")
_TRAILING_PERCENT_RE = re.compile(r"\d(?:\.\d+)?%\s*$")
_YEAR_19_20_RE = re.compile(r"(?:19|20)\d{2}")
_SIMPLE_NUM_RANGE_RE = re.compile(r"(\d+)\s*([-–—])\s*(\d+)")
_LATIN_WORDS_RE = re.compile(r"[A-Za-z]+")
_REV_URL_HINT_RE = re.compile(r"//:sptth\b|//:ptth\b|\.www\b", re.I)
_VERSION_PREFIX_RE = re.compile(r"^(?:v|[A-Za-z]+-)")
_ENUM_HYPHEN_RE = re.compile(
    r"(^|[\s(«]|(?<=[وفبكل]))-([٠-٩]+|[0-9]{1,2})(?=[\s\u0621-\u064A])"
)
_ENUM_COLON_RE = re.compile(
    r"(^|[\s(«]):\s*([0-9\u0660-\u0669\u06F0-\u06F9]+)(?=[\s\u0621-\u064A])"
)


def _solid_ltr_candidate(run: str) -> str:
    """Strip only edge punctuation permitted by `_LTR_RUN`."""
    return run.strip().rstrip(".,;:!?")


def _is_solid_ltr_block(run: str) -> bool:
    """Return whether *run* is an atomic mixed-direction token sequence.

    Dates, page ranges, phone numbers, versions, URLs, and Latin/number hybrids are
    semantic units. Once the surrounding grapheme sequence is reversed,
    flipping such a run again corrupts digits, separators, or Latin word order.
    """
    candidate = _solid_ltr_candidate(run)
    if not candidate:
        return False
    parts = candidate.split()
    if len(parts) > 1 and all(_is_solid_ltr_block(p) for p in parts):
        return True
    return any(
        pattern.fullmatch(candidate)
        for pattern in (
            _SOLID_DATE,
            _SOLID_RANGE,
            _SOLID_CHAIN_RANGE,
            _SOLID_PHONE,
            _SOLID_VERSION,
            _SOLID_EMAIL,
            _SOLID_TIME,
            _SOLID_PERCENT,
            _SOLID_HYBRID,
            _SOLID_URL,
        )
    )


def _solid_ltr_quality(run: str) -> float:
    """Score the direction of a solid block without linguistic guessing."""
    candidate = _solid_ltr_candidate(run)
    if not candidate:
        return -100.0
    if _SOLID_HYBRID.fullmatch(candidate):
        score = 0.0
        tokens = candidate.split()
        if tokens and tokens[0][:1].isalpha():
            score += 2.0
        for token in tokens:
            letters = "".join(ch for ch in token if ch.isalpha())
            if len(letters) >= 2:
                if token[0].isupper() and token[-1].islower():
                    score += 2.0
                if token[0].islower() and token[-1].isupper():
                    score -= 2.0
        return score
    parts = candidate.split()
    if len(parts) > 1:
        return sum(_solid_ltr_quality(p) for p in parts)
    score = 0.0
    if _SOLID_URL.fullmatch(candidate):
        score += 35.0
    if _REV_URL_HINT_RE.search(candidate):
        score -= 35.0
    date = _SOLID_DATE.fullmatch(candidate)
    if date:
        parts = re.split(r"[-–—]", candidate)
        if parts[-1].startswith(("19", "20")):
            score += 12.0
        if len(parts[0]) <= 2:
            score += 1.0
    page_range = _SOLID_RANGE.fullmatch(candidate)
    if page_range:
        left, right = re.split(r"[-–—]", candidate)
        left_i, right_i = int(left), int(right)
        if not left.startswith("0"):
            score += 3.0
        if left_i <= right_i:
            score += 1.0
        # A two-part token can be a DD-MM date or a page range. Prefer
        # DD-MM only when the alternative is calendar-invalid; otherwise keep
        # the geometrically recovered order and let page-range normalization
        # handle explicit `ص.`/`p.` ranges later.
        if 1 <= left_i <= 31 and 1 <= right_i <= 12:
            score += 8.0
        elif 1 <= left_i <= 12 < right_i <= 31:
            score -= 8.0
    if _SOLID_CHAIN_RANGE.fullmatch(candidate):
        try:
            num_parts = [int(p) for p in re.split(r"[-–—]", candidate)]
            if len(num_parts) >= 3:
                if all(a < b for a, b in zip(num_parts, num_parts[1:])):
                    score += 15.0
                elif all(a > b for a, b in zip(num_parts, num_parts[1:])):
                    score -= 15.0
        except ValueError:
            pass
    if (
        _SOLID_PHONE.fullmatch(candidate)
        and candidate.startswith(("+", "0"))
        and not _SOLID_RANGE.fullmatch(candidate)
    ):
        score += 8.0
    time = _SOLID_TIME.fullmatch(candidate)
    if time:
        hour, minute = (int(part) for part in candidate.split(":", 1))
        score += 8.0 if hour < 24 and minute < 60 else -8.0
    percent = _SOLID_PERCENT.fullmatch(candidate)
    if percent:
        score += 4.0 if candidate.endswith("%") else 0.0
        score -= 4.0 if candidate.startswith("%") else 0.0
    if _SOLID_VERSION.fullmatch(candidate) and _VERSION_PREFIX_RE.match(candidate):
        score += 6.0
    if _SOLID_EMAIL.fullmatch(candidate):
        score += 10.0
    return score


_CURRENCY_CODE = re.compile(
    r"\b(?:USD|EUR|GBP|IQD|SAR|AED|YER|OMR|KWD|BHD|QAR|EGP|JOD)\b",
    re.IGNORECASE,
)

_PAGE_RANGE_SAD = re.compile(r"(ص\s*\.?\s*)(\d+)\s*([-–—])\s*(\d+)")
_PAGE_RANGE_SAD_AFTER = re.compile(r"(\d+)\s*([-–—])\s*(\d+)(\s*\.?\s*ص\b)")
_PAGE_RANGE_P = re.compile(
    r"\b(p{1,2}\s*\.?\s*)(\d+)\s*([-–—])\s*(\d+)",
    re.IGNORECASE,
)
_LEADING_DOT_YEAR = re.compile(r"(?<![\d.])\.(\d{4})\.?\b")
_LEADING_DOT_AFTER_AR = re.compile(
    r"(?<=[\s\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF])\.(\d{2,})\b"
)
_DOUBLE_SENTENCE_DOTS = re.compile(r"(?<!\.)\.\.(?!\.)")

#: Arabic shadda — must precede vowel marks on the same base (UAX #9 / CLDR).
_SHADDA = "\u0651"


def _is_markable_base(ch: str) -> bool:
    """True if *ch* is a letter that may carry combining marks."""
    return bool(ch) and ch != "\u0640" and unicodedata.category(ch).startswith("L")


def _fix_unbalanced_pairs(
    text: str,
    open_ch: str,
    close_ch: str,
    predicate: Any = None,
    max_len: int = 1000,
) -> str:
    if open_ch not in text or close_ch not in text:
        return text
    chars = list(text)
    n = len(chars)
    i = 0
    while i < n:
        if chars[i] == open_ch:
            # Properly opened pair: skip until closed
            j = i + 1
            while j < n and chars[j] not in (open_ch, close_ch, "\n"):
                j += 1
            if j < n and chars[j] == close_ch:
                i = j + 1
                continue
        elif chars[i] == close_ch:
            # Orphan close at depth 0: look for an orphan open following it
            j = i + 1
            while j < n and chars[j] not in (open_ch, close_ch, "\n"):
                j += 1
            if j < n and chars[j] == open_ch and (j - i - 1) <= max_len:
                inner = "".join(chars[i + 1 : j])
                if predicate is None or predicate(inner):
                    chars[i], chars[j] = open_ch, close_ch
                    i = j + 1
                    continue
        i += 1
    return "".join(chars)


#: حروفٌ صغيرةٌ علوية في الرسم العثماني (ۥ ۦ): فئتها Lm «حرفٌ مُعدِّل»
#: لا Mn، لكن سلوكها في التخزين المعكوس علاميّ محض — تسبق قاعدتها
#: وتلزمها، فتُعامَل معاملة العلامات في العناقيد وإلا انقلبت وحيدةً.
ATTACHABLE_SMALL_LETTERS = frozenset("\u06e5\u06e6")


def _build_attachable_regex() -> re.Pattern[str]:
    cps = [
        cp
        for cp in range(0x110000)
        if unicodedata.category(chr(cp)) == "Mn" or chr(cp) in ATTACHABLE_SMALL_LETTERS
    ]
    ranges: list[list[int]] = []
    for cp in cps:
        if not ranges or cp > ranges[-1][1] + 1:
            ranges.append([cp, cp])
        else:
            ranges[-1][1] = cp
    parts = [
        re.escape(chr(a)) if a == b else f"{re.escape(chr(a))}-{re.escape(chr(b))}"
        for a, b in ranges
    ]
    return re.compile("[" + "".join(parts) + "]")


_ATTACHABLE_RE = _build_attachable_regex()


def _is_attachable(ch: str) -> bool:
    """هل يلزم هذا المحرف قاعدته في العناقيد (علامة أو حرف صغير علوي)؟"""
    return unicodedata.category(ch) == "Mn" or ch in ATTACHABLE_SMALL_LETTERS


def order_combining_marks(marks: str) -> str:
    """
    Canonical mark order on one base: **shadda, then vowels/other Mn**.

    PDF streams and nearest-base binding can append marks in any order
    (``ُّ`` vs ``ُّ``). Stacked Arabic is conventionally shadda then vowel
    (``حَقٌّ`` not ``حٌّق`` with shadda after tanwin on the wrong slot).

    >>> order_combining_marks("\u064c\u0651")  # dammatan then shadda in
    '\u0651\u064c'
    >>> order_combining_marks("\u0651\u064e")  # already shadda + fatha
    '\u0651\u064e'
    """
    if not marks or len(marks) == 1 or _SHADDA not in marks:
        return marks
    shadda = [c for c in marks if c == _SHADDA]
    rest = [c for c in marks if c != _SHADDA]
    return "".join(shadda) + "".join(rest)


def _with_ordered_marks(cluster: str) -> str:
    """Reorder combining marks inside a base+marks cluster."""
    if len(cluster) < 2:
        return cluster
    base, marks = cluster[0], cluster[1:]
    if not marks:
        return cluster
    return base + order_combining_marks(marks)


def grapheme_clusters(
    text: str, *, forward_flank_marks: bool = False
) -> list[str]:
    """
    Split *text* into grapheme clusters: base letter + its combining marks.

    **The reverse unit is the cluster, not the code point.** Combining marks
    (category Mn) have zero advance width and share their base's position;
    reversing code points tears a mark off its letter:

        أولاً  →  [code-point reverse]  →  أوًلا

    Unicode logical order puts marks *after* their base. Visual-order PDF
    streams emit marks under two competing conventions:

    * **Cluster-preserving**: each base+mark pair stays adjacent, so a
      word-internal mark is always *preceded by its own base* and
      backward-glues correctly.
    * **Pure code-point reverse** (MuPDF على النص المُشكَّل مثلاً): the
      mark precedes its base; a word-internal mark then sits *between two
      bases*.

    An Mn strictly between two letter bases is genuinely ambiguous under
    the two conventions — unless the stream itself is already *proven*
    reversed (بوابة الدرجة ٢ أو إنقاذ السطر). عندئذٍ يقلب البرهانُ العملة:
    ``forward_flank_marks=True`` يجعل جريان العلامات المحصور بين قاعدتين
    يلزم القاعدة **التالية** بدل السابقة، فتعود الحركات إلى حروفها
    («إسلاميَّة» لا «إسلاميةَّ»). خارجهما يظل الربط الخلفي كما هو: علامة
    نهاية الكلمة لا يليها أساس تبقى على قاعدتها.

    **Grapheme Cluster Protection (P0):**

    * Mn after a letter base → glue to that base (logical Unicode).
    * Mn otherwise → hold as *pending* and glue onto the next letter base.
    * Never glue Mn onto whitespace or punctuation.
    * Orphan marks at end of line attach to the last letter base if any.
    * Marks on a base are ordered: shadda before vowels (P1).
    * Mark runs are decided as ONE unit, never split across bases.

    Within each cluster, marks stay in logical order (base then marks). Only
    the sequence of clusters is reversed by :func:`reverse_visual_line`.

    >>> grapheme_clusters("\\u062b\\u0627\\u0646\\u064a\\u0627\\u064b.")
    ['ث', 'ا', 'ن', 'ي', 'اً', '.']
    >>> grapheme_clusters("\\u064e\\u0628")  # visual: fatha before beh
    ['بَ']
    >>> grapheme_clusters(" \\u064e\\u0628")  # mark after space, before letter
    [' ', 'بَ']
    """
    if not text:
        return []
    # مسار سريع: إذا خلا السطر من أي علامة تشكيل أو حرف صغير علوي،
    # فكل محرف هو عنقود مستقل بذاته — توفير 4x في نصوص PDF غير المشكولة.
    if not _ATTACHABLE_RE.search(text):
        return list(text)

    out: list[str] = []
    pending: list[str] = []
    n = len(text)
    i = 0

    while i < n:
        ch = text[i]
        if _is_attachable(ch):
            # جريانُ العلامات المتتالية وحدةُ قرارٍ واحدة — لا تُشطر بين قاعدتين.
            j = i
            while j < n and _is_attachable(text[j]):
                j += 1
            run = text[i:j]
            if forward_flank_marks:
                # الانعكاس الخام قلب تسلسل العلامات هو أيضاً؛ نعيده
                # أينما ذهب هذا الجريان — للقاعدة السابقة أو التالية.
                run = run[::-1]
            prev_base = bool(out) and (_is_markable_base(out[-1][0]) or out[-1][0] == "\u0640")
            next_base = j < n and (_is_markable_base(text[j]) or text[j] == "\u0640")
            if forward_flank_marks and prev_base and next_base:
                # برهان الانعكاس قائم: العلامات تعود للقاعدة التالية،
                # وبترتيبها الأصلي — فالانعكاس الخام قلب تسلسلها هو أيضاً.
                pending.extend(run)
            elif prev_base:
                out[-1] = _with_ordered_marks(out[-1] + run)
            else:
                pending.extend(run)
            i = j
            continue
        if _is_markable_base(ch) or ch == "\u0640":
            if pending:
                out.append(_with_ordered_marks(ch + "".join(pending)))
                pending.clear()
            else:
                out.append(ch)
        else:
            out.append(ch)
        i += 1

    if pending:
        marks = "".join(pending)
        for i in range(len(out) - 1, -1, -1):
            if out[i] and (_is_markable_base(out[i][0]) or out[i][0] == "\u0640"):
                out[i] = _with_ordered_marks(out[i] + marks)
                break
        else:
            out.append(marks)
    return out


@dataclass
class ReorderConfig:
    """مفاتيح إصلاح الاتجاه."""

    protect_ltr_runs: bool = True
    mirror_brackets: bool = True

    #: اعكس العناقيد لا المحارف. لا تطفئه إلا لتشخيصٍ مقارن.
    cluster_aware: bool = True

    #: عالج كل سطر على حدة. صحيح دائماً تقريباً: الانعكاس ظاهرة سطرية،
    #: لأن مُصدِّر PDF يبني كل سطر مستقلاً.
    per_line: bool = True

    #: بعد العكس: فضّل الشكل الأحسن تشكيلاً للجزيرة LTR بدل عكس أعمى.
    smart_ltr_restore: bool = True

    #: صفّ نطاقات الصفحات بجانب «ص» / p. تصاعدياً.
    normalize_page_ranges: bool = True

    #: أعد أقواس المبالغ المنقلبة ``)…(`` → ``(…)`` حول LTR.
    repair_ltr_parens: bool = True

    #: انقل نقطة الجملة الملتصقة بسنة/رقم إلى طرف الجزيرة الصحيح.
    relocate_sentence_punct: bool = True

    #: حين يكون الانعكاس **مثبتاً** (بوابة الدرجة ٢/إنقاذ السطر): جريان
    #: العلامات المحصور بين قاعدتين يلزم القاعدة التالية — اتفاقية
    #: الانعكاس الخام التي ينتجها MuPDF على النص المُشكَّل. افتراضه False
    #: يحافظ على العقد العنقودية لمن يستدعي reverse_visual_line مباشرة.
    forward_flank_marks: bool = False


def _mirror(ch: str) -> str:
    return MIRROR_PAIRS.get(ch, ch)


def _ltr_wellformed_score(s: str) -> float:
    """
    درجة «معقولية» جزيرة LTR — أعلى = أجدر أن تُبقى دون إعادة عكس.

    تُميّز ``USD 1,250.00`` عن ``00.052,1 DSU`` و``2024`` عن ``4202``.
    """
    if not s:
        return -100.0
    score = 0.0
    t = s.strip()

    # أصفار بادئة مشبوهة (041، 00.052) لا في الكسور العشرية السليمة.
    if _SUSPICIOUS_LEADING_ZERO_RE.search(t):
        score -= 5.0

    if _THOUSANDS_GROUP_RE.search(t):
        score += 6.0
    if _DECIMAL_CENTS_RE.search(t):
        score += 3.0
    if _CURRENCY_CODE.search(t):
        score += 5.0
    if any(c in t for c in "$€£"):
        score += 2.0

    # نسبة مئوية: الرقم ثم % لا العكس.
    if _TRAILING_PERCENT_RE.search(t):
        score += 3.0
    if t.startswith("%"):
        score -= 1.5

    core = t.strip(".,;:%")
    if _YEAR_19_20_RE.fullmatch(core):
        score += 6.0

    # كسور اعتيادية: كسر حقيقي (بسط < مقام <= 100) يفضّل على المقلوب
    m_frac = re.fullmatch(r"(\d+)/(\d+)", core)
    if m_frac:
        fa, fb = int(m_frac.group(1)), int(m_frac.group(2))
        if 0 < fa < fb <= 100:
            score += 6.0
        elif fa > fb and fb > 0:
            score -= 6.0

    m = _SIMPLE_NUM_RANGE_RE.fullmatch(t)
    if m:
        left, right = m.group(1), m.group(3)
        if left.startswith("0") or right.startswith("0"):
            score -= 4.0
        # لا نفضّل التصاعد بقوة: تواريخ 13-7 شائعة؛ هامش صغير فقط.
        try:
            if int(left) <= int(right):
                score += 0.3
        except ValueError:
            pass

    if t[:1] in ",":
        score -= 4.0
    if t.startswith(".") and not re.match(r"\.\d+$", t):
        score -= 2.0

    for w in _LATIN_WORDS_RE.findall(t):
        if w.isupper() and 2 <= len(w) <= 5:
            score += 2.0
        elif len(w) >= 3:
            vowels = sum(c in "aeiouAEIOU" for c in w)
            score += 0.5 if vowels else -1.0

    return score


def _restore_one_ltr_run(run: str, *, smart: bool) -> str:
    """استعادة جزيرة LTR بعد عكس السطر."""
    if not smart:
        return run[::-1]
    flipped = run[::-1]
    if _is_solid_ltr_block(run):
        if not _is_solid_ltr_block(flipped):
            return run
        if _solid_ltr_quality(run) >= _solid_ltr_quality(flipped):
            return run
        return flipped
    candidate = _solid_ltr_candidate(run)
    s0 = _ltr_wellformed_score(candidate)
    s1 = _ltr_wellformed_score(candidate[::-1])
    # إن تفوّقت الصيغة الحالية بهامش واضح أبقِها (مبلغ سليم بعد عكس كامل).
    if s0 > s1 + _LTR_SCORE_MARGIN:
        return run
    if s1 > s0 + _LTR_SCORE_MARGIN:
        return flipped
    # الافتراضي الهندسي: أعد عكس LTR.
    return flipped


_PAGE_RANGE_CONTEXT = re.compile(
    r"(?:^|[\s()])(?:ص|p{1,2})\s*\.?\s*$",
    re.IGNORECASE,
)


def _restore_ltr_runs(text: str, *, smart: bool) -> str:
    if not _HAS_LTR_ATOM_RE.search(text):
        return text

    def repl(match: re.Match[str]) -> str:
        run = match.group(0)
        candidate = _solid_ltr_candidate(run)
        before = text[: match.start()]
        if _PAGE_RANGE_CONTEXT.search(before):
            # The range or page number is adjacent to an explicit page marker.
            if _SOLID_RANGE.fullmatch(candidate):
                return run[::-1]
            if candidate.isdigit():
                return run
        return _restore_one_ltr_run(run, smart=smart)

    return _LTR_RUN.sub(repl, text)


def _looks_ltr_heavy(inner: str) -> bool:
    s = inner.strip()
    if not s:
        return False
    if _CURRENCY_CODE.search(s) or any(c in s for c in "$€£%"):
        return True
    ltr = sum(
        1
        for c in s
        if c.isdigit()
        or ("A" <= c <= "Z")
        or ("a" <= c <= "z")
        or c in ".,-+/$€£% \t"
    )
    return (ltr / len(s)) >= 0.65 and any(c.isdigit() or c.isalpha() for c in s)


def repair_inverted_ltr_parens(text: str) -> str:
    """
    ``) -USD 1,250.00 (`` بعد المرآة → ``(-USD 1,250.00)``.

    >>> repair_inverted_ltr_parens("الصافي )-USD 1,250.00(")
    'الصافي (-USD 1,250.00)'
    """
    if ")" not in text or "(" not in text:
        return text
    return _fix_unbalanced_pairs(text, "(", ")", predicate=_looks_ltr_heavy, max_len=48)


def _swap_range_if_descending(a: str, b: str) -> tuple[str, str]:
    try:
        ia, ib = int(a), int(b)
    except ValueError:
        return a, b
    if ia > ib:
        return b, a
    return a, b


def normalize_page_ranges(text: str) -> str:
    """
    صفّ نطاقات الصفحات بجانب «ص» / p. من الأصغر للأكبر.

    >>> normalize_page_ranges("مرجع البحث (ص. 140-125)")
    'مرجع البحث (ص. 125-140)'
    """
    if not text or ("-" not in text and "–" not in text and "—" not in text):
        return text

    def sad(m: re.Match[str]) -> str:
        a, b = _swap_range_if_descending(m.group(2), m.group(4))
        return f"{m.group(1)}{a}{m.group(3)}{b}"

    def sad_after(m: re.Match[str]) -> str:
        a, b = _swap_range_if_descending(m.group(1), m.group(3))
        return f"{a}{m.group(2)}{b}{m.group(4)}"

    def pfx(m: re.Match[str]) -> str:
        a, b = _swap_range_if_descending(m.group(2), m.group(4))
        return f"{m.group(1)}{a}{m.group(3)}{b}"

    out = _PAGE_RANGE_SAD.sub(sad, text)
    out = _PAGE_RANGE_SAD_AFTER.sub(sad_after, out)
    out = _PAGE_RANGE_P.sub(pfx, out)
    return out


_CURRENCY_INVERTED_MAP: dict[str, str] = {
    "ع.د": "د.ع",
    "ع. د": "د.ع",
    "س.ر": "ر.س",
    "س. ر": "ر.س",
    "م.ج": "ج.م",
    "م. ج": "ج.م",
    "ك.د": "د.ك",
    "ك. د": "د.ك",
    "إ.د": "د.إ",
    "إ. د": "د.إ",
    "ع.ر": "ر.ع",
    "ع. ر": "ر.ع",
    "ق.ر": "ر.ق",
    "ق. ر": "ر.ق",
    "ب.د": "د.ب",
    "ب. د": "د.ب",
    "أ.د": "د.أ",
    "أ. د": "د.أ",
}
_CURRENCY_INVERTED_RE = re.compile(
    r"\b(ع\.\s*د|س\.\s*ر|م\.\s*ج|ك\.\s*د|إ\.\s*د|ع\.\s*ر|ق\.\s*ر|ب\.\s*د|أ\.\s*د)\s+(\d+(?:[.,]\d+)?)\b"
)


def fix_currency(text: str) -> str:
    """إصلاح ترتيب العملات العربية المنقلبة مع الأرقام (مثل ع.د 100 -> 100 د.ع)."""
    if not text or "." not in text:
        return text

    def repl(m: re.Match[str]) -> str:
        curr = re.sub(r"\s+", "", m.group(1))
        fixed_curr = _CURRENCY_INVERTED_MAP.get(m.group(1), _CURRENCY_INVERTED_MAP.get(curr, curr))
        return f"{m.group(2)} {fixed_curr}"

    return _CURRENCY_INVERTED_RE.sub(repl, text)


_BIDI_OPENERS: frozenset[str] = frozenset({"\u202a", "\u202b", "\u202d", "\u202e"})
_BIDI_ISOLATE_OPENERS: frozenset[str] = frozenset({"\u2066", "\u2067", "\u2068"})
_BIDI_ALL_CONTROLS: frozenset[str] = frozenset({
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
    "\u2066", "\u2067", "\u2068", "\u2069",
})


def balance_bidi_controls(text: str) -> str:
    """
    موازنة علامات التحكم الاتجاهي في اليونيكود (BiDi Stack Balancer).

    1) يعكس أزواج الفتح والإغلاق المنقلبة بفعل عكس النص (\u202c...\u202e -> \u202e...\u202c).
    2) يمنع تسميم الطرفية عبر إغلاق أي علامة RLO/LRO/LRE/RLE مفتوحة بمحرف \u202c.
    3) يتخلص من علامات الإغلاق الشاردة التي لا يسبقها فتح في السطر.
    """
    if not any(c in text for c in _BIDI_ALL_CONTROLS):
        return text

    chars = list(text)
    n = len(chars)

    # 1. مبادلة علامات الفتح والإغلاق المنقلبة بفعل العكس البصري
    for i in range(n):
        if chars[i] == "\u202c":
            for j in range(n - 1, i, -1):
                if chars[j] in _BIDI_OPENERS:
                    chars[i], chars[j] = chars[j], chars[i]
                    break
        elif chars[i] == "\u2069":
            for j in range(n - 1, i, -1):
                if chars[j] in _BIDI_ISOLATE_OPENERS:
                    chars[i], chars[j] = chars[j], chars[i]
                    break

    # 2. مكدس موازنة علامات التحكم لتفادي التسميم
    stack: list[str] = []
    res: list[str] = []
    for c in chars:
        if c in _BIDI_OPENERS or c in _BIDI_ISOLATE_OPENERS:
            stack.append(c)
            res.append(c)
        elif c == "\u202c":
            idx = -1
            for k in range(len(stack) - 1, -1, -1):
                if stack[k] in _BIDI_OPENERS:
                    idx = k
                    break
            if idx != -1:
                stack.pop(idx)
                res.append(c)
            # إهمال علامة الإغلاق الشاردة غير المفتوحة
        elif c == "\u2069":
            idx = -1
            for k in range(len(stack) - 1, -1, -1):
                if stack[k] in _BIDI_ISOLATE_OPENERS:
                    idx = k
                    break
            if idx != -1:
                stack.pop(idx)
                res.append(c)
            # إهمال علامة الإغلاق الشاردة
        else:
            res.append(c)

    # إغلاق أي علامة تحكم بقيت مفتوحة في نهاية السطر
    while stack:
        op = stack.pop()
        if op in _BIDI_OPENERS:
            res.append("\u202c")
        elif op in _BIDI_ISOLATE_OPENERS:
            res.append("\u2069")

    return "".join(res)


def relocate_sentence_punctuation(text: str) -> str:
    """
    انقل النقطة الملتصقة بمقدمة سنة/رقم إلى نهايتها (ترقيم جملة).

    >>> relocate_sentence_punctuation("يتم في عام .2024")
    'يتم في عام 2024.'
    """
    if not text or "." not in text:
        return text
    out = _LEADING_DOT_YEAR.sub(r"\1.", text)
    out = _LEADING_DOT_AFTER_AR.sub(r"\1.", out)
    out = _DOUBLE_SENTENCE_DOTS.sub(".", out)
    return out


def reverse_visual_line(line: str, config: ReorderConfig | None = None) -> str:
    """
    يحوّل سطراً مخزَّناً بصرياً إلى ترتيبه المنطقي.

    >>> reverse_visual_line("ابحرم")
    'مرحبا'

    ويحمي الأرقام من الانقلاب:

    >>> reverse_visual_line("2024 ماع")
    'عام 2024'

    والعلامة تلزم حرفها ولا تنفصل عنه:

    >>> reverse_visual_line(".\u0627\u064b\u064a\u0646\u0627\u062b")
    'ثانياً.'
    """
    cfg = config or ReorderConfig()
    line = replace_surrogates(line).rstrip(" \t")
    if not line:
        return line

    # 1. فحص سطور الجداول النصية (Markdown / ASCII Table)
    stripped = line.strip()
    if (
        stripped.startswith("|")
        and stripped.endswith("|")
        and stripped.count("|") >= 2
        and not all(c in "-:| \t" for c in stripped)
    ):
        # سطر جدول حقيقي: اعكس خلايا السطر دون قلب ترتيب الأعمدة مع حفظ الهوامش البيضاء
        cells = line.split("|")
        rev_cells = []
        for cell in cells:
            if not cell.strip():
                rev_cells.append(cell)
            else:
                l_pad = len(cell) - len(cell.lstrip())
                r_pad = len(cell) - len(cell.rstrip())
                rev = reverse_visual_line(cell.strip(), cfg)
                rev_cells.append(f"{' ' * l_pad}{rev}{' ' * r_pad}")
        out_table = "|".join(rev_cells)
        return fix_currency(out_table)

    # 2. تحديد علامات التشكيل المتقدمة تلقائياً في السطور المشكولة المعكوسة
    forward_flank = cfg.forward_flank_marks
    if not forward_flank and any(
        t and unicodedata.category(t[0]) == "Mn" for t in line.split()
    ):
        forward_flank = True

    # 3. فحص مواضع هوامش نهاية السطر المنقلبة
    has_leading_dot = line.lstrip().startswith(".")
    has_trailing_footnote = bool(
        re.search(r"[()\[\]][0-9\u0660-\u0669]+[()\[\]]$", line.rstrip())
    )

    units = (
        grapheme_clusters(line, forward_flank_marks=forward_flank)
        if cfg.cluster_aware
        else list(line)
    )
    out = "".join(reversed(units))

    if cfg.protect_ltr_runs:
        # بعد عكس السطر: استعد LTR (ذكي أو تقليدي).
        out = _restore_ltr_runs(out, smart=cfg.smart_ltr_restore)

    if cfg.mirror_brackets:
        if _MIRROR_CHARS_RE.search(out):
            out = out.translate(_MIRROR_TABLE)
        # Inverted quotation marks from visual reversal: »نص« -> «نص»
        if "«" in out and "»" in out:
            out = _fix_unbalanced_pairs(out, "«", "»")
        # Inverted Arabic item enumeration markers from visual reversal: -١ -> ١-, : ٢ -> ٢:
        if "-" in out:
            out = _ENUM_HYPHEN_RE.sub(r"\g<1>\g<2>-", out)
        if ":" in out:
            out = _ENUM_COLON_RE.sub(r"\g<1>\g<2>:", out)

    if cfg.repair_ltr_parens:
        out = repair_inverted_ltr_parens(out)

    if cfg.normalize_page_ranges:
        out = normalize_page_ranges(out)

    if cfg.relocate_sentence_punct:
        out = relocate_sentence_punctuation(out)

    # 4. إعادة تموضع رقم الهامش المقذوف إلى بداية السطر
    if has_leading_dot and has_trailing_footnote:
        m_fn = re.match(r"^([()\[\]][0-9\u0660-\u0669]+[()\[\]])\s+(.+)$", out)
        if m_fn:
            out = f"{m_fn.group(2)} {m_fn.group(1)}"

    # 5. إصلاح العملات المنقلبة
    out = fix_currency(out)

    # 6. موازنة محارف التحكم الاتجاهي BiDi لمنع تسميم الطرفيات
    out = balance_bidi_controls(out)

    return out


def fix_order(text: str, config: ReorderConfig | None = None) -> str:
    """يطبّق `reverse_visual_line` على النص، سطراً سطراً افتراضياً."""
    cfg = config or ReorderConfig()
    if not cfg.per_line or "\n" not in text:
        return reverse_visual_line(text, cfg)
    return "\n".join(reverse_visual_line(ln, cfg) for ln in text.split("\n"))
