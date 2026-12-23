"""Synthetic-audio disclosure text and the watermark hook (implemented in Phase 2)."""
from __future__ import annotations

from typing import Protocol, Sequence

DISCLOSURE_FA = "این صدا به‌صورت مصنوعی و با رضایت گوینده تولید شده است."
DISCLOSURE_EN = "This audio is synthetic and was generated with the speaker's consent."


def disclosure_text(lang: str = "fa") -> str:
    return {"fa": DISCLOSURE_FA, "en": DISCLOSURE_EN}[lang]


class Watermarker(Protocol):
    def embed(self, audio: Sequence[float], sample_rate: int) -> Sequence[float]: ...
