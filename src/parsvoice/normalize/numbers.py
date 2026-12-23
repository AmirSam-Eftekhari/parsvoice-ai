"""Persian number verbalisation (cardinals, ordinals, decimals, digit strings).

Pure Python, no dependencies. Supports integers below 10**15; larger values are
read digit by digit by the caller.
"""
from __future__ import annotations

ZWNJ = "\u200c"

_UNITS = [
    "صفر", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه", "ده",
    "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده",
]
_TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
_HUNDREDS = [
    "", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد",
]
_SCALES = ["", "هزار", "میلیون", "میلیارد", "تریلیون"]
_DECIMAL_PLACES = {1: "دهم", 2: "صدم", 3: "هزارم", 4: "ده‌هزارم", 5: "صد‌هزارم", 6: "میلیونیم"}

MAX_SPELLABLE = 10**15 - 1


def _group_to_words(n: int) -> str:
    """Words for 0 < n < 1000."""
    parts: list[str] = []
    h, rest = divmod(n, 100)
    if h:
        parts.append(_HUNDREDS[h])
    if rest:
        if rest < 20:
            parts.append(_UNITS[rest])
        else:
            t, u = divmod(rest, 10)
            parts.append(_TENS[t])
            if u:
                parts.append(_UNITS[u])
    return " و ".join(parts)


def int_to_words(n: int) -> str:
    """Cardinal number in Persian words. 1000 -> 'هزار', 1_000_000 -> 'یک میلیون'."""
    if n < 0:
        return "منفی " + int_to_words(-n)
    if n > MAX_SPELLABLE:
        raise ValueError(f"number too large to spell: {n}")
    if n == 0:
        return _UNITS[0]
    groups: list[int] = []
    while n:
        n, g = divmod(n, 1000)
        groups.append(g)
    parts: list[str] = []
    for idx in range(len(groups) - 1, -1, -1):
        g = groups[idx]
        if not g:
            continue
        words = _group_to_words(g)
        if idx == 0:
            parts.append(words)
        elif g == 1 and idx == 1:
            parts.append(_SCALES[1])  # 'هزار', not 'یک هزار'
        else:
            parts.append(f"{words} {_SCALES[idx]}")
    return " و ".join(parts)


def int_to_ordinal(n: int) -> str:
    """Ordinal in Persian words: 1 'یکم', 3 'سوم', 23 'بیست و سوم', 30 'سی‌ام'."""
    if n <= 0:
        raise ValueError("ordinals must be positive")
    words = int_to_words(n)
    if words == "سه" or words.endswith(" سه"):
        return words[:-2] + "سوم"
    if words.endswith("ی"):  # 'سی'
        return words + ZWNJ + "ام"
    return words + "م"


def digits_to_words(digits: str) -> str:
    """Read a digit string digit by digit: '0912' -> 'صفر نه یک دو'."""
    return " ".join(_UNITS[int(c)] for c in digits if c.isdigit())


def decimal_to_words(int_part: str, frac_part: str, style: str = "standard") -> str:
    """'3', '14' -> 'سه ممیز چهارده صدم' (standard) or 'سه ممیز چهارده' (compact).

    'compact' mirrors the Audio8-Persian training normalizer (no place-value word);
    fractions with leading zeros are read digit by digit in that style.
    """
    frac = frac_part.rstrip("0") or "0"
    int_words = int_to_words(int(int_part))
    if frac == "0":
        return int_words
    if style == "compact":
        if frac.startswith("0"):
            return f"{int_words} ممیز {digits_to_words(frac)}"
        return f"{int_words} ممیز {int_to_words(int(frac))}"
    places = len(frac)
    if places not in _DECIMAL_PLACES:
        return f"{int_words} ممیز {digits_to_words(frac)}"
    return f"{int_words} ممیز {int_to_words(int(frac))} {_DECIMAL_PLACES[places]}"


def number_token_to_words(token: str, decimal_style: str = "standard") -> str:
    """Verbalise one ASCII numeric token (digits, optional '.', no sign, no separators).

    Leading-zero strings and values beyond MAX_SPELLABLE are read digit by digit.
    """
    if "." in token:
        ip, fp = token.split(".", 1)
        if len(ip) > 1 and ip.startswith("0"):
            return digits_to_words(token.replace(".", ""))
        return decimal_to_words(ip, fp, decimal_style)
    if len(token) > 1 and token.startswith("0"):
        return digits_to_words(token)
    value = int(token)
    if value > MAX_SPELLABLE:
        return digits_to_words(token)
    return int_to_words(value)
