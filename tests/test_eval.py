import math

import pytest

from parsvoice.eval import (
    cer, cosine_similarity, make_annotation_template, real_time_factor,
    run_case, score_annotations, score_transcript, tokenize, wer,
)
from parsvoice.engines import SynthesisRequest, get_engine


def test_tokenize_equates_zwnj_and_space_and_punctuation():
    assert tokenize("می‌رود، او!") == tokenize("می رود او")


def test_wer_basic():
    assert wer(["a", "b", "c", "d"], ["a", "x", "c", "d"]) == 0.25
    assert wer([], []) == 0.0
    assert wer(["a"], []) == 1.0


def test_cer_basic():
    assert cer("سلام", "سلام") == 0.0
    assert cer("کتاب", "کتان") == pytest.approx(0.25)


def test_omitted_words_detected():
    s = score_transcript("من امروز به مدرسه رفتم", "من به مدرسه رفتم")
    assert s.omitted_words == ("امروز",) and s.omitted_count == 1 and s.repeated_count == 0


def test_repeated_words_detected():
    s = score_transcript("من به مدرسه رفتم", "من به به مدرسه رفتم")
    assert s.repeated_events == (("به", 1),) and s.repeated_count == 1
    assert s.omitted_count == 0


def test_repeated_phrase_detected_once():
    s = score_transcript("من به مدرسه رفتم", "من به مدرسه به مدرسه رفتم")
    assert s.repeated_events == (("به مدرسه", 1),)


def test_repetition_present_in_reference_is_not_counted():
    s = score_transcript("خیلی خیلی خوب", "خیلی خیلی خوب")
    assert s.repeated_count == 0 and s.wer == 0.0


def test_substitution_only():
    s = score_transcript("او رفت", "او نرفت")
    assert s.substitutions == (("رفت", "نرفت"),) and not s.inserted_words and not s.omitted_words


def test_insertion_only():
    s = score_transcript("او رفت", "او رفت حتما")
    assert s.inserted_words == ("حتما",) and not s.substitutions


def test_cosine_similarity():
    assert cosine_similarity([1, 0], [1, 0]) == 1.0
    assert cosine_similarity([1, 0], [0, 1]) == 0.0
    assert cosine_similarity([1, 1], [-1, -1]) == pytest.approx(-1.0)
    with pytest.raises(ValueError):
        cosine_similarity([0, 0], [1, 1])


def test_rtf():
    assert real_time_factor(30, 60) == 0.5
    with pytest.raises(ValueError):
        real_time_factor(1, 0)


def test_pronunciation_annotation_roundtrip(tmp_path):
    p = tmp_path / "ann.csv"
    n = make_annotation_template("مرد شجاع آمد", p)
    assert n == 3
    p.write_text(p.read_text("utf-8").replace("0,مرد,,", "0,مرد,error,").replace(
        "1,شجاع,,", "1,شجاع,ok,").replace("2,آمد,,", "2,آمد,unclear,"), "utf-8")
    r = score_annotations(p)
    assert r["error"] == 1 and r["ok"] == 1 and r["unclear"] == 1 and r["error_rate"] == 0.5


def test_unlabelled_annotations_rejected(tmp_path):
    p = tmp_path / "ann.csv"
    make_annotation_template("سلام", p)
    with pytest.raises(ValueError):
        score_annotations(p)


def test_runner_plumbing_with_test_double(tmp_path):
    text = "سلام دنیا. این یک آزمون است."
    req = SynthesisRequest(text, tmp_path / "ref.wav")
    rep = run_case(get_engine("dummy"), req, asr=lambda a, sr: "سلام دنیا این آزمون است",
                   reference_embedding=[1.0, 0.0], embedder=lambda a, sr: [1.0, 0.0], max_chars=20)
    assert rep["synthetic_test_engine"] is True
    assert rep["omitted_words"] == ["یک"] and rep["omitted_count"] == 1
    assert rep["speaker_similarity"] == 1.0
    assert rep["pronunciation_error_rate"] is None and rep["peak_vram_mb"] is None
    assert rep["chunks"] >= 2 and not math.isnan(rep["rtf"])
