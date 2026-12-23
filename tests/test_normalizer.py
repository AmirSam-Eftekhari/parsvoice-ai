import re

import pytest

from golden.normalize_cases import CASES, Z
from parsvoice.normalize import NormalizationError, NormalizerConfig, normalize, normalize_text
from parsvoice.normalize.numbers import int_to_ordinal, int_to_words


@pytest.mark.parametrize("cid,inp,expected", CASES, ids=[c[0] for c in CASES])
def test_golden(cid, inp, expected):
    assert normalize_text(inp) == expected


@pytest.mark.parametrize("cid,inp,_", CASES, ids=[c[0] for c in CASES])
def test_idempotent(cid, inp, _):
    once = normalize_text(inp)
    assert normalize_text(once) == once


@pytest.mark.parametrize("cid,inp,_", CASES, ids=[c[0] for c in CASES])
def test_no_digits_left(cid, inp, _):
    assert not re.search(r"\d", normalize_text(inp))


def test_cardinals_exhaustive_small():
    # Every number 0..9999 is spelled without digits and without double spaces.
    for n in range(10000):
        w = int_to_words(n)
        assert w and "  " not in w and not re.search(r"\d", w)


def test_cardinal_edges():
    assert int_to_words(1001) == "هزار و یک"
    assert int_to_words(2000) == "دو هزار"
    assert int_to_words(1_000_001) == "یک میلیون و یک"
    assert int_to_words(10**12) == "یک تریلیون"
    with pytest.raises(ValueError):
        int_to_words(10**15)


@pytest.mark.parametrize(
    "n,word",
    [(1, "یکم"), (2, "دوم"), (3, "سوم"), (10, "دهم"), (13, "سیزدهم"), (20, "بیستم"),
     (23, "بیست و سوم"), (30, f"سی{Z}ام"), (31, "سی و یکم"), (100, "صدم")],
)
def test_ordinals(n, word):
    assert int_to_ordinal(n) == word


def test_invalid_date_warns_and_does_not_crash():
    r = normalize("1405/13/40")
    assert any("date" in w for w in r.warnings)
    assert not re.search(r"\d", r.text)


def test_huge_number_read_digitwise():
    assert normalize_text("1" + "0" * 20).startswith("یک صفر صفر")


def test_unknown_latin_warns_by_default():
    r = normalize("hello دنیا")
    assert "hello" in r.text and any("hello" in w for w in r.warnings)


def test_unknown_latin_error_mode():
    with pytest.raises(NormalizationError):
        normalize("hello", NormalizerConfig(unknown_latin="error"))


def test_unknown_latin_drop_mode():
    assert normalize_text("سلام hello", NormalizerConfig(unknown_latin="drop")) == "سلام."


def test_url_flagged():
    assert any("URL" in w for w in normalize("سایت https://example.com را ببین").warnings)


def test_ambiguity_flagged_with_offsets():
    r = normalize("او مرد خوبی بود")
    assert [a.word for a in r.ambiguities] == ["مرد"]
    assert r.text[r.ambiguities[0].start :].startswith("مرد")
    assert len(r.ambiguities[0].candidates) == 2


def test_override_replaces_and_clears_flag():
    r = normalize("او مرد", NormalizerConfig(pronunciation_overrides={"مرد": "مُرد"}))
    assert "مُرد" in r.text and not r.ambiguities


def test_empty_input():
    assert normalize_text("") == ""
    assert normalize_text("   \n  ") == ""


def test_zwnj_preserved_and_invisibles_removed():
    assert normalize_text(f"می{Z}رود\u200b\u200f") == f"می{Z}رود."


def test_benchmark_passage_normalizes_cleanly():
    from pathlib import Path

    text = (Path(__file__).parents[1] / "benchmarks/data/one_minute_fa.txt").read_text("utf-8")
    r = normalize(text)
    assert not re.search(r"[\dA-Za-z]", r.text)
    assert r.warnings == ()
    assert {a.word for a in r.ambiguities} == {"مرد", "شیر"}
    assert 150 <= len(r.text.split()) <= 200
