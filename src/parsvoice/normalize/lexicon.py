"""Static lexicons for the Persian normalizer.

Everything here is data a human can review. Ambiguity entries list candidate
readings; the normalizer never silently picks one (it flags the token, and the
caller may supply a pronunciation override).
"""
from __future__ import annotations

JALALI_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]
GREGORIAN_MONTHS = [
    "ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن",
    "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر",
]
# Textual dates: 'می' (May) is deliberately excluded because it collides with the
# verb prefix 'می' ("می‌رود").
TEXT_MONTHS = set(JALALI_MONTHS) | set(GREGORIAN_MONTHS)

LETTER_NAMES = {
    "a": "ای", "b": "بی", "c": "سی", "d": "دی", "e": "ای", "f": "اف", "g": "جی",
    "h": "اچ", "i": "آی", "j": "جی", "k": "کی", "l": "ال", "m": "ام", "n": "ان",
    "o": "او", "p": "پی", "q": "کیو", "r": "آر", "s": "اس", "t": "تی", "u": "یو",
    "v": "وی", "w": "دابلیو", "x": "ایکس", "y": "وای", "z": "زد",
}

# Common Latin-script terms in Persian tech text -> Persian-script reading.
LATIN_LEXICON = {
    "ai": "ای آی", "ml": "ام ال", "gpu": "جی پی یو", "cpu": "سی پی یو",
    "api": "ای پی آی", "usb": "یو اس بی", "tts": "تی تی اس", "asr": "ای اس آر",
    "python": "پایتون", "pytorch": "پایتورچ", "google": "گوگل", "gradio": "گرادیو",
    "windows": "ویندوز", "linux": "لینوکس", "android": "اندروید", "iphone": "آیفون",
    "wifi": "وای‌فای", "github": "گیت‌هاب", "youtube": "یوتیوب", "telegram": "تلگرام",
    "instagram": "اینستاگرام", "whatsapp": "واتس‌اپ", "ok": "اوکی", "online": "آنلاین",
    "email": "ایمیل", "nvidia": "انویدیا", "cuda": "کودا", "demo": "دمو",
    "app": "اپ", "web": "وب", "video": "ویدیو", "audio": "آدیو",
}

# Heteronyms: same Persian spelling, different pronunciation/meaning. Flagged only.
AMBIGUOUS_WORDS = {
    "مرد": ["mard (man)", "mord (died)"],
    "کرد": ["kord (Kurd)", "kard (did)"],
    "شیر": ["shir (milk / lion / tap)"],
    "علم": ["elm (science)", "alam (flag)"],
    "گرد": ["gerd (round)", "gard (dust)"],
    "برد": ["bord (won/took)", "bord (board, loanword)"],
    "زد": ["zad (hit)", "zed (letter Z)"],
}
