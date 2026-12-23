"""Sentence-aware chunking for long-form synthesis.

Guarantee (tested): joining the chunks with spaces reproduces exactly the same
word sequence as the input, so chunking can never drop or duplicate words.
"""
from __future__ import annotations

import re

_SENTENCE_END = re.compile(r"(?<=[.!؟?…؛])\s+")
_CLAUSE_END = re.compile(r"(?<=[،,:])\s+")


def _hard_split(words: list[str], max_chars: int) -> list[str]:
    out: list[str] = []
    cur: list[str] = []
    size = 0
    for w in words:
        add = len(w) + (1 if cur else 0)
        if cur and size + add > max_chars:
            out.append(" ".join(cur))
            cur, size = [w], len(w)
        else:
            cur.append(w)
            size += add
    if cur:
        out.append(" ".join(cur))
    return out


def _split_long(sentence: str, max_chars: int) -> list[str]:
    if len(sentence) <= max_chars:
        return [sentence]
    pieces: list[str] = []
    for clause in _CLAUSE_END.split(sentence):
        pieces.extend(_split_long_clause(clause, max_chars))
    return pieces


def _split_long_clause(clause: str, max_chars: int) -> list[str]:
    return [clause] if len(clause) <= max_chars else _hard_split(clause.split(), max_chars)


def split_text(text: str, max_chars: int = 150) -> list[str]:
    """Split normalised text into chunks of at most ``max_chars`` characters
    (a single word longer than that is kept whole). Sentences are packed
    greedily so chunks end on sentence or clause boundaries where possible.
    """
    if max_chars < 20:
        raise ValueError("max_chars must be >= 20")
    text = " ".join(text.split())
    if not text:
        return []
    units: list[str] = []
    for sent in _SENTENCE_END.split(text):
        units.extend(_split_long(sent, max_chars))
    chunks: list[str] = []
    cur = ""
    for u in units:
        if cur and len(cur) + 1 + len(u) > max_chars:
            chunks.append(cur)
            cur = u
        else:
            cur = f"{cur} {u}" if cur else u
    if cur:
        chunks.append(cur)
    return chunks
