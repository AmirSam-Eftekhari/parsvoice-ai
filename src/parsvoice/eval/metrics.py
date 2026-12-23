"""Transcript-level metrics. Pure Python; ASR and speaker models are injected.

Reference text is the *normalised* text that was sent to the TTS engine; the
hypothesis is an independent ASR transcript of the generated audio.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Sequence

ZWNJ = "\u200c"


def tokenize(text: str, zwnj: str = "split") -> list[str]:
    """Lowercase, unify Arabic/Persian letters, drop punctuation.

    ``zwnj="split"`` treats ZWNJ as a word break ('می‌رود' -> 'می','رود');
    ``zwnj="join"`` deletes it ('میرود'). Persian compound spacing is inconsistent
    between TTS input and ASR output, so word-level metrics are reported both ways.
    """
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.translate({ord("ي"): "ی", ord("ك"): "ک", ord(ZWNJ): " " if zwnj == "split" else None})
    text = re.sub(r"[\u064b-\u0652\u0640]", "", text)
    text = re.sub(r"[^\w\s]|_", " ", text)
    return text.split()


@dataclass(frozen=True)
class AlignmentOp:
    op: str  # 'ok' | 'sub' | 'del' | 'ins'
    ref: str | None
    hyp: str | None


def align_tokens(ref: Sequence[str], hyp: Sequence[str]) -> list[AlignmentOp]:
    n, m = len(ref), len(hyp)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    ops: list[AlignmentOp] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append(AlignmentOp("ok" if ref[i - 1] == hyp[j - 1] else "sub", ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(AlignmentOp("del", ref[i - 1], None))
            i -= 1
        else:
            ops.append(AlignmentOp("ins", None, hyp[j - 1]))
            j -= 1
    ops.reverse()
    return ops


def wer(ref: Sequence[str], hyp: Sequence[str]) -> float:
    if not ref:
        return 0.0 if not hyp else 1.0
    errs = sum(1 for o in align_tokens(ref, hyp) if o.op != "ok")
    return errs / len(ref)


def cer(ref_text: str, hyp_text: str) -> float:
    r = list("".join(tokenize(ref_text)))
    h = list("".join(tokenize(hyp_text)))
    return wer(r, h)


def _repeat_events(tokens: Sequence[str], max_n: int = 3) -> dict[tuple[str, ...], int]:
    """Adjacent repeated n-grams (longest first, each token consumed once)."""
    consumed = [False] * len(tokens)
    events: dict[tuple[str, ...], int] = {}
    for n in range(max_n, 0, -1):
        i = 0
        while i + 2 * n <= len(tokens):
            a, b = tokens[i : i + n], tokens[i + n : i + 2 * n]
            if a == b and not any(consumed[i : i + 2 * n]):
                key = tuple(a)
                events[key] = events.get(key, 0) + 1
                for k in range(i + n, i + 2 * n):
                    consumed[k] = True
                i += n
            else:
                i += 1
    return events


@dataclass(frozen=True)
class TranscriptScore:
    ref_words: int
    wer: float
    cer: float
    omitted_words: tuple[str, ...]
    inserted_words: tuple[str, ...]
    substitutions: tuple[tuple[str, str], ...]
    repeated_events: tuple[tuple[str, int], ...]  # (n-gram text, unexpected count)
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def omitted_count(self) -> int:
        return len(self.omitted_words)

    @property
    def repeated_count(self) -> int:
        return sum(c for _, c in self.repeated_events)


def score_transcript(reference_text: str, hypothesis_text: str, zwnj: str = "split") -> TranscriptScore:
    ref, hyp = tokenize(reference_text, zwnj), tokenize(hypothesis_text, zwnj)
    ops = align_tokens(ref, hyp)
    ref_ev, hyp_ev = _repeat_events(ref), _repeat_events(hyp)
    unexpected = [
        (" ".join(k), v - ref_ev.get(k, 0))
        for k, v in sorted(hyp_ev.items())
        if v > ref_ev.get(k, 0)
    ]
    return TranscriptScore(
        ref_words=len(ref),
        wer=wer(ref, hyp),
        cer=cer(reference_text, hypothesis_text),
        omitted_words=tuple(o.ref for o in ops if o.op == "del" and o.ref),
        inserted_words=tuple(o.hyp for o in ops if o.op == "ins" and o.hyp),
        substitutions=tuple((o.ref, o.hyp) for o in ops if o.op == "sub" and o.ref and o.hyp),
        repeated_events=tuple(unexpected),
    )


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        raise ValueError("embeddings must be non-empty and the same length")
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        raise ValueError("zero-norm embedding")
    return dot / (na * nb)


def real_time_factor(generation_seconds: float, audio_seconds: float) -> float:
    """RTF = generation time / audio duration (lower is faster; <1 is faster than real time)."""
    if audio_seconds <= 0:
        raise ValueError("audio duration must be positive")
    return generation_seconds / audio_seconds
