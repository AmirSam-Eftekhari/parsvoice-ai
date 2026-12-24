import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from parsvoice.audit import scan_python_source
from parsvoice.consent import ConsentError, ConsentRecord
from parsvoice.engines import LicenseError, SynthesisRequest, require_commercial_ok
from parsvoice.engines.audio8 import (
    Audio8PersianEngine, Revisions, SamplingParams, audio8_text, check_transformers_version, parse_version,
    MAX_REFERENCE_AUDIO_BYTES, validate_reference_audio,
)
from parsvoice.engines.base import EngineNotAvailableError
from parsvoice.eval import (
    AudioCheckConfig, BenchmarkConfig, CompletenessError, analyze_audio, make_ratings_template,
    run_benchmark, score_ratings, verify_chunks,
)
from parsvoice.eval.wavio import read_wav, write_wav
from parsvoice.normalize import NormalizerConfig, normalize_text

ROOT = Path(__file__).resolve().parents[1]
SR = 24000
Z = "\u200c"


# ---------------- fake backend: exercises the adapter + runner, NOT the real model ----------------
class FakeBackend:
    def __init__(self, vram=1234.5, finished=True, amp=0.3):
        self.vram, self.finished, self.amp, self.calls = vram, finished, amp, []

    def load(self):
        return {"fake": True}

    def generate(self, text, reference_audio, reference_text, seed, params):
        self.calls.append((text, reference_text, seed))
        n = int(SR * max(0.3, 0.06 * len(text)))
        t = np.arange(n) / SR
        return {"audio": (self.amp * np.sin(2 * np.pi * 220 * t)).astype(np.float32), "sample_rate": SR,
                "finished": self.finished, "generation_seconds": 0.01 * len(text) / 10, "peak_vram_mb": self.vram}

    def unload(self):
        pass


@pytest.fixture
def ref(tmp_path):
    p = tmp_path / "ref.wav"
    write_wav(p, 0.1 * np.sin(np.arange(SR) / 10), SR)
    rec = ConsentRecord("Speaker A", True, "unit test", hashlib.sha256(p.read_bytes()).hexdigest(),
                        datetime.now(timezone.utc).isoformat())
    return p, rec


TEXT = (ROOT / "benchmarks/data/one_minute_fa.txt").read_text("utf-8")


def echo_asr(audio, sr):  # perfect "ASR": only for plumbing tests, never a result
    return ECHO["text"]


ECHO = {"text": ""}


def run(tmp_path, ref, backend=None, asr=None, cfg=None):
    eng = Audio8PersianEngine(backend or FakeBackend())
    return run_benchmark(eng, TEXT, ref[0], "متن مرجع", ref[1], tmp_path / "out", asr=asr,
                         config=cfg or BenchmarkConfig(min_duration_s=0, max_duration_s=1e9))


# ---------------- adapter ----------------
def test_audio8_never_production_eligible():
    eng = Audio8PersianEngine(FakeBackend())
    assert eng.license.commercial_ok is None and eng.experimental
    with pytest.raises(LicenseError):
        require_commercial_ok(eng)


def test_zwnj_stripped_for_engine_only():
    assert audio8_text(f"می{Z}رود") == "میرود"
    assert Z in normalize_text("می رود")  # the app-level normalizer keeps it


def test_chunk_too_long_and_missing_reference_text(tmp_path):
    eng = Audio8PersianEngine(FakeBackend())
    with pytest.raises(ValueError):
        eng.synthesize(SynthesisRequest("ب" * 200, tmp_path / "r.wav", "x"))
    with pytest.raises(ValueError, match="transcript"):
        eng.synthesize(SynthesisRequest("سلام", tmp_path / "r.wav", None))


def test_reference_text_passed_without_zwnj(tmp_path):
    b = FakeBackend()
    wav = tmp_path / "r.wav"
    write_wav(wav, 0.1 * np.sin(np.arange(SR) / 10), SR)
    Audio8PersianEngine(b).synthesize(SynthesisRequest("سلام", wav, f"می{Z}رود", seed=7))
    assert b.calls == [("سلام", "میرود", 7)]


def test_reference_audio_rejects_empty_file(tmp_path):
    path = tmp_path / "empty.wav"
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        validate_reference_audio(path)


def test_reference_audio_rejects_file_over_size_limit(tmp_path):
    path = tmp_path / "oversized.wav"
    with path.open("wb") as f:
        f.truncate(MAX_REFERENCE_AUDIO_BYTES + 1)

    with pytest.raises(ValueError, match="50 MiB"):
        validate_reference_audio(path)


def test_reference_audio_rejects_invalid_container(tmp_path):
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"not an audio file")
    with pytest.raises(ValueError, match="corrupt or unreadable"):
        validate_reference_audio(path)


def test_reference_audio_rejects_duration_over_limit(tmp_path):
    path = tmp_path / "long.wav"
    sf.write(path, np.zeros(31 * 8000, dtype=np.float32), 8000)
    with pytest.raises(ValueError, match="30-second"):
        validate_reference_audio(path)


def test_reference_audio_rejects_non_finite_samples(tmp_path):
    path = tmp_path / "nonfinite.wav"
    audio = np.zeros(8000, dtype=np.float32)
    audio[100] = np.nan
    sf.write(path, audio, 8000, subtype="FLOAT")
    with pytest.raises(ValueError, match="non-finite"):
        validate_reference_audio(path)


def test_reference_audio_accepts_valid_mono_and_stereo(tmp_path):
    mono = tmp_path / "mono.wav"
    stereo = tmp_path / "stereo.wav"
    sf.write(mono, np.zeros(8000, dtype=np.float32), 8000)
    sf.write(stereo, np.zeros((8000, 2), dtype=np.float32), 8000)
    assert validate_reference_audio(mono) == mono
    assert validate_reference_audio(stereo) == stereo


def test_transformers_version_gate():
    check_transformers_version("4.57.6")
    for bad in ("4.56.2", "5.0.0", "5.27.1"):
        with pytest.raises(EngineNotAvailableError):
            check_transformers_version(bad)
    assert parse_version("4.57") == (4, 57, 0)


PINNED_SHA = "ef86d9470f4615245609c00e42a2d4e3ad95f74a"


def test_revisions_must_be_pinned_and_reviewed(tmp_path):
    f = ROOT / "envs/audio8/revisions.json"
    r = Revisions.from_file(f)
    # The pinned commit must never change by accident; changing it needs a deliberate test edit.
    assert r.model_revision == PINNED_SHA
    # Human sign-off is never set automatically: while it is null the adapter must refuse to load.
    if r.remote_code_reviewed_at is None:
        with pytest.raises(EngineNotAvailableError, match="reviewed"):
            r.require_ready()
    with pytest.raises(EngineNotAvailableError, match="40-hex"):
        Revisions("a/b", None, None, "2026-12-16").require_ready()
    with pytest.raises(EngineNotAvailableError, match="reviewed"):
        Revisions("a/b", "a" * 40, None, None).require_ready()
    Revisions("a/b", "a" * 40, None, "2026-12-16").require_ready()
    with pytest.raises(EngineNotAvailableError):
        Revisions("a/b", "main", None, "2026-12-16").require_ready()


# ---------------- audio checks ----------------
def tone(sec=2.0, amp=0.3):
    t = np.arange(int(SR * sec)) / SR
    return amp * np.sin(2 * np.pi * 220 * t)


def test_clean_audio_has_no_flags():
    r = analyze_audio(tone(), SR, [])
    assert not any(r["flags"].values()) and r["clipped_samples"] == 0


def test_clipping_detected():
    x = tone(amp=1.5).clip(-1, 1)
    r = analyze_audio(x, SR)
    assert r["flags"]["clipping"] and r["clipped_fraction"] > 0.1


def test_click_and_boundary_discontinuity_detected():
    x = tone()
    b = SR
    x[b:] += 0.0
    x[b - 1] = -0.8
    x[b] = 0.8  # hard jump across the join
    r = analyze_audio(x, SR, [b])
    assert r["flags"]["hard_clicks"] and r["flags"]["boundary_discontinuity"]
    assert r["boundaries"][0]["flag"]


def test_long_internal_silence_and_edges():
    x = np.concatenate([np.zeros(SR // 2), tone(1), np.zeros(SR * 2), tone(1), np.zeros(SR // 4)])
    r = analyze_audio(x, SR)
    assert r["flags"]["long_internal_silence"]
    assert r["silence"]["leading_s"] == pytest.approx(0.5, abs=0.03)
    assert r["silence"]["trailing_s"] == pytest.approx(0.25, abs=0.03)
    assert r["silence"]["longest_internal_s"] == pytest.approx(2.0, abs=0.05)


def test_non_finite_and_empty():
    x = tone()
    x[10] = np.nan
    assert analyze_audio(x, SR)["flags"]["non_finite"]
    assert "error" in analyze_audio(np.array([]), SR)


# ---------------- benchmark runner ----------------
def test_chunk_verification():
    verify_chunks("الف ب پ", ["الف ب", "پ"])
    with pytest.raises(CompletenessError):
        verify_chunks("الف ب پ", ["الف", "پ"])
    with pytest.raises(CompletenessError):
        verify_chunks("الف ب پ", ["الف ب", "ب پ"])


def test_report_structure_and_nulls(tmp_path, ref):
    rep = run(tmp_path, ref)
    out = tmp_path / "out"
    for f in ("report.json", "chunks.csv", "one_minute_x.wav" if False else "run.wav", "DISCLOSURE.txt",
              "human_pronunciation_annotations.csv", "human_naturalness_ratings.csv"):
        assert (out / f).exists(), f
    assert rep["automated_asr"] is None and rep["automated_speaker"] is None   # not measured -> null
    assert rep["human"]["pronunciation_error_rate"] is None and rep["human"]["naturalness_mos"] is None
    assert rep["timing_resources"]["peak_vram_mb"] == 1234.5
    assert rep["timing_resources"]["chunks"] == len(list((out / "chunks").glob("*.wav"))) > 3
    pf = rep["pass_fail"]
    assert pf["no_omitted_words_asr"] == pf["no_repeated_words_asr"] == "not_measured"
    assert pf["pronunciation_human_rated"] == pf["naturalness_human_rated"] == "not_measured"
    assert pf["production_license_clearance"] == "unresolved" and pf["watermark_applied"] == "not_implemented"
    assert rep["production_eligible"] is False and rep["public_demo_allowed"] is False
    json.loads((out / "report.json").read_text("utf-8"))


def test_vram_null_when_backend_reports_none(tmp_path, ref):
    rep = run(tmp_path, ref, backend=FakeBackend(vram=None))
    assert rep["timing_resources"]["peak_vram_mb"] is None
    assert rep["pass_fail"]["vram_measured"] == "not_measured"


def test_truncation_detected(tmp_path, ref):
    rep = run(tmp_path, ref, backend=FakeBackend(finished=False))
    assert rep["pass_fail"]["no_generation_truncation"] == "fail" and rep["truncated_chunks"]


def test_unknown_finished_is_not_a_pass(tmp_path, ref):
    b = FakeBackend()
    b.finished = None
    assert run(tmp_path, ref, backend=b)["pass_fail"]["no_generation_truncation"] == "not_measured"


def test_clipping_fails_pass_fail(tmp_path, ref):
    rep = run(tmp_path, ref, backend=FakeBackend(amp=2.0))
    assert rep["pass_fail"]["no_clipping"] == "fail"


def test_asr_omission_and_repetition_reach_the_report(tmp_path, ref):
    from parsvoice.normalize import normalize
    norm = normalize(TEXT).text
    words = norm.split()
    broken = words[:20] + words[21:40] + [words[39]] + words[40:]  # drop word 20, repeat word 39
    rep = run(tmp_path, ref, asr=lambda a, sr: " ".join(broken))
    a = rep["automated_asr"]
    assert a["omitted_count_lower_bound"] >= 1 and a["repeated_count_lower_bound"] >= 1
    assert rep["pass_fail"]["no_omitted_words_asr"] == "fail" and rep["pass_fail"]["no_repeated_words_asr"] == "fail"
    assert words[20] in a["zwnj_split"]["omitted_words"]


def test_perfect_echo_asr_passes_completeness(tmp_path, ref):
    from parsvoice.normalize import normalize
    ECHO["text"] = normalize(TEXT).text
    rep = run(tmp_path, ref, asr=echo_asr)
    assert rep["automated_asr"]["cer"] == 0.0
    assert rep["pass_fail"]["no_omitted_words_asr"] == rep["pass_fail"]["no_repeated_words_asr"] == "pass"


def test_consent_is_enforced_before_synthesis(tmp_path, ref):
    eng = Audio8PersianEngine(b := FakeBackend())
    bad = ConsentRecord("X", True, "s", "0" * 64, datetime.now(timezone.utc).isoformat())
    with pytest.raises(ConsentError):
        run_benchmark(eng, TEXT, ref[0], "t", bad, tmp_path / "o")
    assert b.calls == []


def test_duration_window_and_gap_boundaries(tmp_path, ref):
    rep = run(tmp_path, ref, cfg=BenchmarkConfig())  # default 50-70 s window; fake audio is shorter
    assert rep["pass_fail"]["duration_about_one_minute"] == "fail"
    audio, sr = read_wav(tmp_path / "out" / "run.wav")
    assert sr == SR and len(audio) / sr == pytest.approx(rep["timing_resources"]["audio_seconds"], abs=0.01)
    n = rep["timing_resources"]["chunks"]
    assert len(rep["automated_signal"]["boundaries"]) == n - 1


# ---------------- other new pieces ----------------
def test_remote_code_scanner_flags_risky_constructs():
    src = "import os, subprocess\nimport requests\nx = eval('1')\nos.system('ls')\nimport torch\ntorch.load('a')\n"
    names = {f.name for f in scan_python_source(src, "m.py")}
    assert {"subprocess", "requests", "eval", "os.system", "torch.load"} <= names
    assert scan_python_source("import torch\nx = 1\n") == []
    assert scan_python_source("def (:", "bad.py")[0].kind == "syntax"


def test_ratings_scoring(tmp_path):
    p = tmp_path / "r.csv"
    make_ratings_template(p)
    assert score_ratings(p)["naturalness_1_5"]["mean"] is None   # empty -> null, not 0
    p.write_text(p.read_text() + "a,4,3,\nb,5,4,\n", "utf-8")
    r = score_ratings(p)
    assert r["raters"] == 2 and r["naturalness_1_5"]["mean"] == 4.5
    p.write_text(p.read_text() + "c,9,3,\n", "utf-8")
    with pytest.raises(ValueError):
        score_ratings(p)


def test_decimal_style_compact_matches_training_style_and_standard_unchanged():
    assert normalize_text("3.14") == "سه ممیز چهارده صدم."
    assert normalize_text("3.14", NormalizerConfig(decimal_style="compact")) == "سه ممیز چهارده."
    assert normalize_text("3.05", NormalizerConfig(decimal_style="compact")) == "سه ممیز صفر پنج."
    assert normalize_text("3.14") == "سه ممیز چهارده صدم."  # no leakage between calls


def test_hardware_check_reports_missing_torch_without_crashing():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/check_hardware.py")], capture_output=True, text=True)
    d = json.loads(r.stdout)
    try:
        import torch  # noqa: F401
    except ImportError:
        assert r.returncode == 1 and d["ok"] is False and d["checks"]["torch_installed"] is False


def test_wav_roundtrip(tmp_path):
    x = tone(0.5)
    write_wav(tmp_path / "a.wav", x, SR)
    y, sr = read_wav(tmp_path / "a.wav")
    assert sr == SR and np.max(np.abs(x - y)) < 1e-3
