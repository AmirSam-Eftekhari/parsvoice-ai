import re

MONTHS = {
    1: "فروردین",
    2: "اردیبهشت",
    3: "خرداد",
    4: "تیر",
    5: "مرداد",
    6: "شهریور",
    7: "مهر",
    8: "آبان",
    9: "آذر",
    10: "دی",
    11: "بهمن",
    12: "اسفند",
}

DIGITS_FA = {
    "0": "صفر",
    "1": "یک",
    "2": "دو",
    "3": "سه",
    "4": "چهار",
    "5": "پنج",
    "6": "شش",
    "7": "هفت",
    "8": "هشت",
    "9": "نه",
}

# Provisional lexicon. Acoustic validation is still required.
TECHNICAL_LEXICON = {
    "PyTorch": "پای‌تورچ",
    "OpenCV": "اوپن سی وی",
    "YOLO": "یولو",
    "GPU": "جی پی یو",
    "CPU": "سی پی یو",
    "AI": "ای آی",
    "ML": "ام ال",
}


def _integer(value, number_to_words):
    if number_to_words is None:
        return value

    try:
        return number_to_words(int(value)).strip()
    except Exception:
        return value


def _decimal(value, number_to_words):
    sign = ""

    if value.startswith(("-", "\u2212")):
        sign = "منفی "
        value = value[1:]

    whole, fraction = value.split(".", 1)
    whole_words = _integer(whole, number_to_words)
    fraction_words = " ".join(
        DIGITS_FA.get(digit, digit) for digit in fraction
    )

    return f"{sign}{whole_words} ممیز {fraction_words}"


def _version(value, number_to_words):
    parts = value.split(".")
    spoken_parts = []

    for part in parts:
        if len(part) > 1 and part.startswith("0"):
            spoken = " ".join(
                DIGITS_FA.get(digit, digit) for digit in part
            )
        else:
            spoken = _integer(part, number_to_words)

        spoken_parts.append(spoken)

    return "، ".join(spoken_parts)


def _grouped_integer(value, number_to_words):
    normalized = value.replace(",", "").replace("\u066c", "")
    return _integer(normalized, number_to_words)


JALALI_BREAKS = [
    -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181,
    1210, 1635, 2060, 2097, 2192, 2262, 2324, 2394,
    2456, 3178,
]



def _jalali_leap(year):
    if year < JALALI_BREAKS[0] or year >= JALALI_BREAKS[-1]:
        raise ValueError("Jalali year outside supported range")

    leap_j = -14
    jp = JALALI_BREAKS[0]
    jump = 0

    for jm in JALALI_BREAKS[1:]:
        jump = jm - jp
        if year < jm:
            break
        leap_j += (jump // 33) * 8 + ((jump % 33) // 4)
        jp = jm

    n = year - jp
    leap_j += (n // 33) * 8 + (((n % 33) + 3) // 4)

    if jump % 33 == 4 and jump - n == 4:
        leap_j += 1

    gy = year + 621
    leap_g = (
        gy // 4
        - (((gy // 100) + 1) * 3 // 4)
        - 150
    )
    march = 20 + leap_j - leap_g

    if jump - n < 6:
        n = n - jump + ((jump + 4) // 33) * 33

    leap = (((n + 1) % 33) - 1) % 4
    if leap == -1:
        leap = 4

    return leap == 0, march


def _valid_jalali_date(year, month, day):
    if not 1 <= month <= 12 or day < 1:
        return False

    if month <= 6:
        return day <= 31

    if month <= 11:
        return day <= 30

    leap, _ = _jalali_leap(year)
    return day <= (30 if leap else 29)


def normalize_spoken_text(text, number_to_words=None):
    """Normalize Persian text for TTS without modifying the active runtime."""

    if not isinstance(text, str):
        raise TypeError("text must be a string")

    if not text:
        return text
    # Unicode character normalization.
    text = (
        text.replace("ي", "ی")
            .replace("ك", "ک")
            .replace("ة", "ه")
            .replace("\u2212", "-")
    )

    # Normalize Persian and Arabic digits to ASCII.
    text = text.translate(
        str.maketrans(
            "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
            "01234567890123456789",
        )
    )

    # Normalize Arabic decimal separator.
    text = text.replace("\u066b", ".")

    # Protect invalid Solar Hijri dates from the generic number normalizer.
    protected_dates = []
    def protect_invalid_date(match):
        year, month, day = map(int, match.groups())
        if _valid_jalali_date(year, month, day):
            return match.group(0)
        token = f"ZXQINVALIDDATE{len(protected_dates)}QXZ"
        protected_dates.append(match.group(0))
        return token

    text = re.sub(
        r"(?<!\d)(14\d{2})/(\d{1,2})/(\d{1,2})(?!\d)",
        protect_invalid_date,
        text,
    )

    # Solar Hijri dates: YYYY/MM/DD.
    def date_replacer(match):
        year, month, day = map(int, match.groups())

        if not _valid_jalali_date(year, month, day):
            return match.group(0)

        return (
            f"{_integer(str(day), number_to_words)} "
            f"{MONTHS[month]} "
            f"{_integer(str(year), number_to_words)}"
        )

    text = re.sub(
        r"(?<!\d)(14\d{2})/(\d{1,2})/(\d{1,2})(?!\d)",
        date_replacer,
        text,
    )

    # CUDA versions must be processed before replacing CUDA itself.
    def cuda_replacer(match):
        version = match.group(1)

        if "." in version:
            spoken = _decimal(version, number_to_words)
        else:
            spoken = _integer(version, number_to_words)

        return "کودا " + spoken

    text = re.sub(
        r"\bCUDA\s+(\d+(?:\.\d+)?)\b",
        cuda_replacer,
        text,
        flags=re.I,
    )

    text = re.sub(r"\bCUDA\b", "کودا", text, flags=re.I)

    # Technical identifiers.
    for source, spoken in TECHNICAL_LEXICON.items():
        text = re.sub(
            rf"\b{re.escape(source)}\b",
            spoken,
            text,
            flags=re.I,
        )

    # RTX product identifiers.
    def rtx_replacer(match):
        return (
            "آر تی ایکس "
            + _integer(match.group(1), number_to_words)
        )

    text = re.sub(
        r"\bRTX\s+(\d{3,5})\b",
        rtx_replacer,
        text,
        flags=re.I,
    )

    # Multi-part software versions: 7.2.1
    text = re.sub(
        r"(?<![\w.])(\d+(?:\.\d+){2,})(?![\w]|\.(?=\d))",
        lambda match: _version(match.group(1), number_to_words),
        text,
    )

    # Two-part versions only when explicitly introduced by a version label.
    text = re.sub(
        r"(?i)(\bversion\s+|\bver\.?\s+|نسخه\s+|ورژن\s+)"
        r"([0-9۰-۹٠-٩]+\.[0-9۰-۹٠-٩]+)(?![\w]|\.(?=\d))",
        lambda match: match.group(1) + _version(
            match.group(2).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")),
            number_to_words
        ),
        text,
    )

    # Clock times: 18:45
    def time_replacer(match):
        hour_value = int(match.group(1))
        minute_value = int(match.group(2))

        if hour_value > 23:
            return match.group(0)

        hour = _integer(match.group(1), number_to_words)

        prefix = match.string[max(0, match.start() - 12):match.start()]
        has_hour_word = re.search(
            r"ساعت(?:ِ)?\s*$", prefix
        ) is not None

        clock_prefix = "" if has_hour_word else "ساعت "

        if minute_value == 0:
            spoken_hour = "صفر" if hour_value == 0 else hour
            return clock_prefix + spoken_hour

        minute = _integer(match.group(2), number_to_words)
        return clock_prefix + hour + " و " + minute + " دقیقه"

    text = re.sub(
        r"(?<!\d)(\d{1,2}):([0-5]\d)(?!\d)",
        time_replacer,
        text,
    )

    # Number token:
    # - optional negative sign
    # - optional valid thousands grouping
    # - optional decimal fraction
    # - optional percent sign
    number_pattern = re.compile(
        r"(?<![\w.,\u066c])"
        r"(?P<sign>-?)"
        r"(?P<integer>"
        r"\d{1,3}(?:[,\u066c]\d{3})+"
        r"|\d+"
        r")"
        r"(?![,\u066c]\d)"
        r"(?P<decimal>\.\d+)?"
        r"(?P<percent>[%\u066a])?"
        r"(?![\w]|\.(?=\d))"
    )

    def number_replacer(match):
        sign = match.group("sign")
        integer = match.group("integer")
        decimal = match.group("decimal")
        percent = match.group("percent")

        if "," in integer or "\u066c" in integer:
            whole_words = _grouped_integer(
                integer, number_to_words
            )
        elif len(integer) > 1 and integer.startswith("0"):
            whole_words = " ".join(
                DIGITS_FA.get(digit, digit) for digit in integer
            )
        else:
            whole_words = _integer(integer, number_to_words)

        if sign:
            whole_words = "منفی " + whole_words

        if decimal:
            fraction = decimal[1:]
            if len(fraction) > 1 and fraction.startswith("0"):
                fraction_words = " ".join(
                    DIGITS_FA.get(digit, digit)
                    for digit in fraction
                )
            else:
                fraction_words = _integer(fraction, number_to_words)
            result = f"{whole_words} ممیز {fraction_words}"
        else:
            result = whole_words

        if percent:
            result += " درصد"

        return result


    text = number_pattern.sub(number_replacer, text)

    # Explicit pronunciation hints for Persian TTS.
    text = text.replace("ممیز", "مُمَیِّز")
    text = re.sub(r"(?<!\w)بتواند(?!\w)", "بِتَوانَد", text)

    # Remove accidental spaces before punctuation.
    text = re.sub(r"\s+([،؛؟.!:])", r"\1", text)

    # Collapse horizontal whitespace without destroying paragraphs.
    lines = [
        re.sub(r"[ \t]+", " ", line).strip()
        for line in text.splitlines()
    ]

    result = "\n".join(lines).strip()
    for index, original in enumerate(protected_dates):
        result = result.replace(f"ZXQINVALIDDATE{index}QXZ", original)
    return result