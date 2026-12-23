"""Persian text normalisation for TTS.

Pipeline (order matters, see inline comments):
  1. unicode / character unification, newline handling
  2. orthography (ZWNJ for 'می'/'ها')          <- before digits become words
  3. phone numbers -> dates -> times -> percent/currency -> ranges ->
     separated numbers -> decimals -> negatives -> integers
  4. Latin-script words (lexicon, acronym spelling, flag unknown)
  5. punctuation clean-up
  6. pronunciation overrides, ambiguity flags

The function is deterministic and idempotent on its own output.
"""
from __future__ import annotations

import contextvars
import re
import unicodedata
from dataclasses import dataclass, field

from . import lexicon as lx
from .numbers import (
    ZWNJ,
    digits_to_words,
    int_to_ordinal,
    int_to_words,
    number_token_to_words,
)

PERSIAN_RE = "\u0600-\u06ff"

_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})
_CHAR_MAP = {
    ord("ي"): "ی", ord("ى"): "ی", ord("ك"): "ک", ord("ة"): "ه",
    ord("٫"): ".", ord("٬"): ",", ord("٪"): "%", ord("ـ"): None,
}
_HARAKAT = re.compile("[\u064b-\u0652\u0670]")
_INVISIBLES = re.compile("[\u200b\u200d\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27bf\ufe0f]")
_MARKDOWN = re.compile(r"[*_`~#•●▪■►]+")

_TERMINALS = ".!؟?…؛;:،"


@dataclass(frozen=True)
class NormalizerConfig:
    # What to do with Latin words not in the lexicon: "keep" (flag a warning),
    # "drop", or "error" (raise NormalizationError).
    unknown_latin: str = "keep"
    # Token -> replacement, applied to whole Persian tokens (user-supplied
    # pronunciation fixes, e.g. {"مرد": "مُرد"}).
    pronunciation_overrides: dict[str, str] = field(default_factory=dict)
    ensure_terminal: bool = True
    # "standard": 3.14 -> 'سه ممیز چهارده صدم'; "compact": 'سه ممیز چهارده'
    decimal_style: str = "standard"


@dataclass(frozen=True)
class Ambiguity:
    word: str
    start: int
    candidates: tuple[str, ...]


@dataclass(frozen=True)
class NormalizationResult:
    text: str
    warnings: tuple[str, ...]
    ambiguities: tuple[Ambiguity, ...]


class NormalizationError(ValueError):
    pass


# --------------------------------------------------------------------------- #
def _sp(s: str) -> str:
    return f" {s} "


def _valid_jalali(y: int, m: int, d: int) -> bool:
    if not (1200 <= y <= 1499 and 1 <= m <= 12 and 1 <= d <= 31):
        return False
    return not (m >= 7 and d > 30)


def _valid_gregorian(y: int, m: int, d: int) -> bool:
    if not (1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31):
        return False
    mdays = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return d <= mdays[m - 1]


def _unify_chars(text: str, warnings: list[str]) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_CHAR_MAP).translate(_DIGIT_MAP)
    text = _HARAKAT.sub("", _INVISIBLES.sub("", text))
    text = _EMOJI.sub(" ", text)
    text = _MARKDOWN.sub(" ", text)
    return text


def _join_lines(text: str) -> str:
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", text) if ln.strip()]
    out = []
    for ln in lines:
        out.append(ln if ln[-1] in _TERMINALS else ln + ".")
    return " ".join(out)


def _orthography(text: str) -> str:
    # 'می' as the month May collides with the verb prefix 'می‌'; rewrite it to
    # the unambiguous spelling 'مه' first (also keeps the pass idempotent).
    text = re.sub(rf"(?<![{PERSIAN_RE}{ZWNJ}])(ماه)\s+می(?![{PERSIAN_RE}{ZWNJ}])", r"\1 مه", text)
    text = re.sub(rf"(\d{{1,2}})\s+می(?=\s+\d{{4}}(?!\d))", r"\1 مه", text)
    # 'می'/'نمی' + space + Persian letter -> ZWNJ
    text = re.sub(
        rf"(?<![{PERSIAN_RE}{ZWNJ}])(ن?می)[ \t]+(?=[{PERSIAN_RE}])", rf"\1{ZWNJ}", text
    )
    # plural 'ها' family detached by a space -> ZWNJ
    text = re.sub(
        rf"(?<=[{PERSIAN_RE}])[ \t]+(ها|های|هایی|هایم|هایت|هایش)(?![{PERSIAN_RE}])",
        rf"{ZWNJ}\1",
        text,
    )
    return text


_DECIMAL_STYLE: contextvars.ContextVar[str] = contextvars.ContextVar("decimal_style", default="standard")


def _num_words(raw: str) -> str:
    return number_token_to_words(raw.replace(",", ""), _DECIMAL_STYLE.get())


_NUM = r"\d+(?:\.\d+)?"
_SEP_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?"


def _numbers(text: str, warnings: list[str]) -> str:
    # --- phone numbers (digit by digit) ---
    text = re.sub(
        r"(?<![\d])(?:\+98|0098|0\d{2}[- ]?|09)\d{7,10}(?!\d)",
        lambda m: _sp(digits_to_words(m.group(0))),
        text,
    )

    # --- numeric dates y/m/d ---
    def numeric_date(m: re.Match[str]) -> str:
        y, mo, d = int(m.group(1)), int(m.group(3)), int(m.group(4))
        if _valid_jalali(y, mo, d):
            months = lx.JALALI_MONTHS
        elif _valid_gregorian(y, mo, d):
            months = lx.GREGORIAN_MONTHS
        else:
            warnings.append(f"unrecognised or invalid date left unresolved: {m.group(0)}")
            return m.group(0).replace("/", " ").replace("-", " ")
        return _sp(f"{int_to_ordinal(d)} {months[mo - 1]} {int_to_words(y)}")

    text = re.sub(r"(?<![\d/.-])(\d{4})([/\-.])(\d{1,2})\2(\d{1,2})(?![\d/-]|\.\d)", numeric_date, text)

    # --- textual dates: '15 خرداد [1405]' ---
    months_alt = "|".join(sorted(lx.TEXT_MONTHS, key=len, reverse=True))
    text = re.sub(
        rf"(?<![\d/.])(\d{{1,2}})\s+({months_alt})(?![{PERSIAN_RE}])",
        lambda m: _sp(f"{int_to_ordinal(int(m.group(1)))} {m.group(2)}")
        if 1 <= int(m.group(1)) <= 31
        else m.group(0),
        text,
    )

    # --- clock times ---
    def clock(m: re.Match[str]) -> str:
        h, mi = int(m.group(1)), m.group(2)
        before = m.string[: m.start()].rstrip()
        prefix = "" if before.endswith("ساعت") else "ساعت "
        words = int_to_words(h)
        if mi != "00":
            words += f" و {int_to_words(int(mi))} دقیقه"
        return _sp(prefix + words)

    text = re.sub(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])", clock, text)

    # --- percent and currency symbols ---
    text = re.sub(
        rf"({_SEP_NUM}|{_NUM})\s*%", lambda m: _sp(_num_words(m.group(1)) + " درصد"), text
    )
    text = re.sub(
        rf"({_SEP_NUM}|{_NUM})\s*\$|\$\s*({_SEP_NUM}|{_NUM})",
        lambda m: _sp(_num_words(m.group(1) or m.group(2)) + " دلار"),
        text,
    )
    text = re.sub(
        rf"({_SEP_NUM}|{_NUM})\s*€|€\s*({_SEP_NUM}|{_NUM})",
        lambda m: _sp(_num_words(m.group(1) or m.group(2)) + " یورو"),
        text,
    )

    # --- ranges '5-10' -> '5 تا 10' (keep as digits for the generic passes) ---
    text = re.sub(r"(?<![\d.])(\d+)\s*[-–—]\s*(\d+)(?!\d|\.\d)", r"\1 تا \2", text)

    # --- numbers with thousands separators, decimals, negatives, integers ---
    text = re.sub(
        rf"(?<![\w.])-(?=\d)", "منفی ", text
    )
    text = re.sub(_SEP_NUM, lambda m: _sp(_num_words(m.group(0))), text)
    text = re.sub(
        r"(?<![\d.])\d+\.\d+(?![\d]|\.\d)", lambda m: _sp(_num_words(m.group(0))), text
    )
    text = re.sub(r"\d+", lambda m: _sp(_num_words(m.group(0))), text)
    return text


def _latin(text: str, cfg: NormalizerConfig, warnings: list[str]) -> str:
    def repl(m: re.Match[str]) -> str:
        tok = m.group(0)
        low = tok.lower()
        if low in lx.LATIN_LEXICON:
            return _sp(lx.LATIN_LEXICON[low])
        if tok.isupper() and 2 <= len(tok) <= 5 and tok.isalpha():
            return _sp(" ".join(lx.LETTER_NAMES[c] for c in low))
        if cfg.unknown_latin == "error":
            raise NormalizationError(f"unknown Latin word: {tok!r}")
        if cfg.unknown_latin == "drop":
            warnings.append(f"dropped unknown Latin word: {tok}")
            return " "
        warnings.append(f"unknown Latin word kept as-is: {tok}")
        return tok

    return re.sub(r"[A-Za-z]+(?:['’][A-Za-z]+)?", repl, text)


def _punctuation(text: str, ensure_terminal: bool) -> str:
    text = text.replace("&", _sp("و"))
    text = re.sub(r"[«»\"“”„‟]", " ", text)
    text = re.sub(r"[()\[\]{}]", "،", text)
    text = re.sub(r"\s[-–—]+\s", "،", text)
    text = text.replace("?", "؟").replace(",", "،").replace(";", "؛")
    text = re.sub(r"\.{2,}|…+", "…", text)
    text = re.sub(r"!{2,}", "!", text)
    text = re.sub(r"؟{2,}", "؟", text)
    text = re.sub(r"[!؟]{2,}", lambda m: m.group(0)[0], text)
    text = re.sub(r"[،]\s*(?:،\s*)+", "،", text)
    text = re.sub(r"\s+([،؛؟!.…:])", r"\1", text)
    text = re.sub(r"([،؛؟!.…:])(?=[^\s،؛؟!.…:])", r"\1 ", text)
    text = re.sub(r"،\s*([.!؟…؛:])", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip(" ،")
    if ensure_terminal and text and text[-1] not in ".!؟…":
        text += "."
    return text


def _overrides_and_flags(
    text: str, cfg: NormalizerConfig
) -> tuple[str, tuple[Ambiguity, ...]]:
    token_re = re.compile(rf"[{PERSIAN_RE}{ZWNJ}]+")
    if cfg.pronunciation_overrides:
        text = token_re.sub(
            lambda m: cfg.pronunciation_overrides.get(m.group(0), m.group(0)), text
        )
    overridden = set(cfg.pronunciation_overrides.values())
    flags = tuple(
        Ambiguity(m.group(0), m.start(), tuple(lx.AMBIGUOUS_WORDS[m.group(0)]))
        for m in token_re.finditer(text)
        if m.group(0) in lx.AMBIGUOUS_WORDS and m.group(0) not in overridden
    )
    return text, flags


def normalize(text: str, config: NormalizerConfig | None = None) -> NormalizationResult:
    """Normalise raw Persian (or mixed Persian/English) text for TTS."""
    cfg = config or NormalizerConfig()
    if cfg.decimal_style not in ("standard", "compact"):
        raise NormalizationError(f"unknown decimal_style: {cfg.decimal_style!r}")
    warnings: list[str] = []
    if re.search(r"https?://|www\.|\S+@\S+\.\S+", text):
        warnings.append("URL/e-mail detected: not verbalised, review manually")
    token = _DECIMAL_STYLE.set(cfg.decimal_style)
    try:
        text = _unify_chars(text, warnings)
        text = _join_lines(text)
        text = _orthography(text)
        text = _numbers(text, warnings)
        text = _latin(text, cfg, warnings)
        text = _punctuation(text, cfg.ensure_terminal)
        text, flags = _overrides_and_flags(text, cfg)
    finally:
        _DECIMAL_STYLE.reset(token)
    return NormalizationResult(text=text, warnings=tuple(warnings), ambiguities=flags)


def normalize_text(text: str, config: NormalizerConfig | None = None) -> str:
    return normalize(text, config).text
