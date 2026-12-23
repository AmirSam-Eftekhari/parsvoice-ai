import random
from pathlib import Path

import pytest

from parsvoice.chunking import split_text
from parsvoice.normalize import normalize_text

PASSAGE = normalize_text(
    (Path(__file__).parents[1] / "benchmarks/data/one_minute_fa.txt").read_text("utf-8")
)


@pytest.mark.parametrize("max_chars", [30, 60, 100, 150, 250, 2000])
def test_no_words_lost_or_duplicated(max_chars):
    chunks = split_text(PASSAGE, max_chars)
    assert " ".join(chunks).split() == PASSAGE.split()
    longest_word = max(len(w) for w in PASSAGE.split())
    assert all(len(c) <= max(max_chars, longest_word) for c in chunks)


def test_prefers_sentence_boundaries():
    chunks = split_text("جمله اول است. جمله دوم است. جمله سوم است.", 30)
    assert all(c.endswith(".") for c in chunks)


def test_long_sentence_split_at_clauses_then_words():
    text = "الف ب پ ت، " * 30 + "پایان."
    chunks = split_text(text, 40)
    assert " ".join(chunks).split() == text.split()


def test_random_texts_roundtrip():
    rng = random.Random(0)
    vocab = ["سلام", "دنیا", "خوب،", "است.", "چرا؟", "کتاب‌ها", "و", "من", "تو"]
    for _ in range(200):
        text = " ".join(rng.choice(vocab) for _ in range(rng.randint(1, 80)))
        for mc in (20, 50, 150):
            assert " ".join(split_text(text, mc)).split() == text.split()


def test_empty_and_invalid():
    assert split_text("   ") == []
    with pytest.raises(ValueError):
        split_text("x", 5)
