"""Tests for the UI-independent logic and renderers (no Gradio, no model, no GPU)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from parsvoice.consent.record import sha256_file
from parsvoice.engines.audio8 import SamplingParams, SnapshotValidationError
from parsvoice.engines.base import EngineNotAvailableError, SynthesisResult
from parsvoice.ui import logic as L
from parsvoice.ui import render as R

ROOT = Path(__file__).resolve().parents[1]


# ----------------------------------------------------------------------------- fakes
class FakeEngine:
    """Stands in for Audio8PersianEngine. NOT a model: returns sine tones."""

    def __init__(self, finished=True, fail_on=None, sr=24000, n=12000):
        self.sampling = SamplingParams()
        self.load_info = {"fake": True}
        self.calls: list = []
        self.seen_sampling: list = []
        self.finished, self.fail_on, self.sr, self.n = finished, fail_on, sr, n

    def load(self):
        pass

    def unload(self):
        self.unloaded = True

    def synthesize(self, req):
        self.calls.append(req)
        self.seen_sampling.append(self.sampling)
        if self.fail_on == len(self.calls):
            raise RuntimeError("boom")
        return SynthesisResult(np.full(self.n, 0.1, dtype=np.float32), self.sr, 0.25,
                               {"finished": self.finished, "peak_vram_mb": 111.0})


def ready_runtime(tmp_path, engine=None, monkeypatch=None):
    rt = L.EngineRuntime(tmp_path, engine_factory=lambda: engine or FakeEngine())
    return rt


@pytest.fixture
def loaded(tmp_path):
    eng = FakeEngine()
    rt = ready_runtime(tmp_path, eng)
    assert rt.load().state == "ready"
    return rt, eng


def job(text="سلام دنیا. این آزمایش است.", **kw):
    plan = L.plan_text(text, "compact")
    return L.SynthesisJob(plan=plan, reference_audio=None, reference_text=None, seed=kw.get("seed", 10),
                          sampling=kw.get("sampling", L.sampling_from_inputs(0.9, 0.9, 50, 300)), decimal_style="compact")


# ----------------------------------------------------------------------------- text plan
def test_plan_empty_and_blocking():
    p = L.plan_text("   ", None)
    assert p.is_empty and p.blocking_problem


def test_plan_matches_synthesis_path():
    p = L.plan_text("قیمت ۳.۱۴ دلار است. سلام دنیا.", "standard")
    assert p.chunk_count >= 1 and "ممیز" in p.normalized
    assert all(len(c) <= L.MAX_CHUNK_CHARS for c in p.chunks)
    assert L.plan_text("قیمت ۳.۱۴", "compact").normalized != L.plan_text("قیمت ۳.۱۴", "standard").normalized


def test_plan_over_limit_blocks():
    p = L.plan_text("الف " * (L.MAX_INPUT_CHARS), None)
    assert p.over_limit and p.blocking_problem


def test_plan_oversize_word_blocks():
    p = L.plan_text("الف" * 400, None)
    assert p.oversize_chunks and p.blocking_problem


def test_bad_decimal_style():
    with pytest.raises(L.UserFacingError):
        L.plan_text("سلام", "weird")


# ----------------------------------------------------------------------------- sampling / seed
def test_sampling_defaults_accepted():
    d = L.DEFAULTS
    s = L.sampling_from_inputs(d.temperature, d.top_p, d.top_k, d.max_frames)
    assert s == d


@pytest.mark.parametrize("args", [(0.0, 0.9, 50, 300), (0.9, 1.5, 50, 300), (0.9, 0.9, 0, 300), (0.9, 0.9, 50, 5000),
                                  (float("nan"), 0.9, 50, 300), (None, 0.9, 50, 300), ("x", 0.9, 50, 300)])
def test_sampling_rejects_invalid(args):
    with pytest.raises(L.UserFacingError):
        L.sampling_from_inputs(*args)


def test_seed_validation():
    assert L.seed_from_input(7) == 7 and L.seed_from_input(None) == L.DEFAULT_SEED
    for bad in (-1, 1.5, L.SEED_MAX + 1, float("inf"), "a"):
        with pytest.raises(L.UserFacingError):
            L.seed_from_input(bad)


# ----------------------------------------------------------------------------- reference
def _wav(tmp_path, name="ref.wav"):
    p = tmp_path / name
    sf.write(p, np.zeros(2400, dtype=np.float32), 24000)
    return p


def _consent(path, **over):
    rec = dict(speaker_name="Sam", consent_given=True, scope="demo", reference_sha256=sha256_file(path),
               recorded_at="2026-01-31T10:00:00+00:00")
    rec.update(over)
    return json.dumps(rec)


def test_reference_optional(tmp_path):
    c = L.check_reference(None, "", "")
    assert c.ready and not c.provided


def test_reference_all_ok(tmp_path):
    w = _wav(tmp_path)
    c = L.check_reference(w, "متن", _consent(w))
    assert c.provided and c.ready


def test_reference_bad_suffix(tmp_path):
    p = tmp_path / "x.mp3"
    p.write_bytes(b"1")
    c = L.check_reference(p, "متن", _consent(p))
    assert not c.ready and c.audio.state == "error" and "WAV" in c.audio.message


def test_reference_missing_transcript_and_consent(tmp_path):
    w = _wav(tmp_path)
    c = L.check_reference(w, "  ", "")
    assert not c.ready and c.transcript.state == "error" and c.consent.state == "error"


@pytest.mark.parametrize("over,needle", [
    ({"consent_given": False}, "رضایت گوینده"), ({"speaker_name": " "}, "نام گوینده"), ({"scope": ""}, "scope"),
    ({"recorded_at": "yesterday"}, "ISO 8601"), ({"reference_sha256": "0" * 64}, "SHA-256")])
def test_consent_errors_are_persian_with_detail(tmp_path, over, needle):
    w = _wav(tmp_path)
    c = L.check_reference(w, "متن", _consent(w, **over))
    assert c.consent.state == "error" and needle in c.consent.message and c.consent.detail


@pytest.mark.parametrize("raw", ["not json", "[1,2]", '{"unknown": 1}', "{}"])
def test_consent_malformed_json(tmp_path, raw):
    w = _wav(tmp_path)
    c = L.check_reference(w, "متن", raw)
    assert c.consent.state == "error" and "JSON" in c.consent.message


# ----------------------------------------------------------------------------- gate / runtime
def _rev(tmp_path, **over):
    d = tmp_path / "envs/audio8"
    d.mkdir(parents=True)
    base = json.loads((ROOT / "envs/audio8/revisions.json").read_text(encoding="utf-8"))
    base.update(over)
    f = d / "revisions.json"
    f.write_text(json.dumps(base), encoding="utf-8")
    return f


def test_gate_unpinned(tmp_path):
    f = _rev(tmp_path, model_revision=None)
    st = L.gate_status(f)
    assert st.state == "unpinned" and not st.can_load


def test_gate_blocked_until_human_review(tmp_path):
    f = _rev(tmp_path, model_revision="a" * 40, remote_code_reviewed_at=None)
    before = f.read_bytes()
    st = L.gate_status(f)
    assert st.state == "blocked" and not st.can_load and not st.can_generate
    assert f.read_bytes() == before, "the UI must never write the review field"


def test_gate_config_error(tmp_path):
    st = L.gate_status(tmp_path / "missing.json")
    assert st.state == "config_error"


def test_runtime_blocked_state_uses_real_gate(tmp_path):
    _rev(tmp_path, model_revision="a" * 40, remote_code_reviewed_at=None)
    rt = L.EngineRuntime(tmp_path)  # default factory => real engine path
    assert rt.status().state == "blocked"


def test_runtime_default_factory_still_fails_closed(tmp_path):
    """Even if the UI is bypassed and load() is called, the engine's own gate refuses."""
    _rev(tmp_path, model_revision="a" * 40, remote_code_reviewed_at=None)
    rt = L.EngineRuntime(tmp_path)
    st = rt.load()
    assert not st.can_generate and rt.engine is None


def test_runtime_load_success_and_idempotent(tmp_path):
    rt = ready_runtime(tmp_path)
    st = rt.load()
    assert st.state == "ready" and st.load_info["fake"] and "load_seconds" in st.load_info
    eng = rt.engine
    rt.load()
    assert rt.engine is eng


def test_runtime_load_failure_is_reported_not_raised(tmp_path):
    class Bad(FakeEngine):
        def load(self):
            raise EngineNotAvailableError("CUDA requested but not available")
    _rev(tmp_path, model_revision="a" * 40, remote_code_reviewed_at="2026-01-01T00:00:00+00:00")
    rt = L.EngineRuntime(tmp_path, engine_factory=Bad)
    st = rt.load()
    assert st.state == "load_failed" and "CUDA" in st.title and "CUDA" in st.detail and st.can_load
    assert rt.engine is None


def test_explain_exception_mapping():
    assert "GPU" in L.explain_exception(type("OutOfMemoryError", (RuntimeError,), {})("CUDA out of memory")).title
    assert "نصب" in L.explain_exception(ImportError("torch")).title
    assert "اسنپ‌شات" in L.explain_exception(SnapshotValidationError("bad")).title
    e = L.explain_exception(KeyError("x"))
    assert e.detail.startswith("KeyError")


# ----------------------------------------------------------------------------- synthesis
def run(rt, j, out):
    events = list(L.iter_synthesis(rt, j, out))
    assert isinstance(events[-1], L.SynthesisOutcome)
    return events


def test_synthesis_writes_inside_outputs_and_metrics(loaded, tmp_path):
    rt, eng = loaded
    out = tmp_path / "outputs"
    j = job("سلام دنیا. " * 40)
    ev = run(rt, j, out)
    o = ev[-1]
    assert o.path.parent == out.resolve() or o.path.parent == out
    assert o.path.is_file() and o.chunk_count == j.plan.chunk_count > 1
    assert [e.done for e in ev[:-1]] == list(range(o.chunk_count + 1))
    expected = o.chunk_count * eng.n + (o.chunk_count - 1) * int(eng.sr * L.PAUSE_SECONDS)
    assert len(o.audio) == expected and sf.info(str(o.path)).frames == expected
    assert o.model_seconds == pytest.approx(0.25 * o.chunk_count) and o.rtf > 0 and o.peak_vram_mb == 111.0
    assert [r.seed for r in eng.calls] == [10 + i for i in range(o.chunk_count)]


def test_synthesis_applies_ui_sampling_and_restores(loaded, tmp_path):
    rt, eng = loaded
    s = L.sampling_from_inputs(1.1, 0.8, 20, 200)
    run(rt, job(sampling=s), tmp_path / "o")
    assert eng.seen_sampling[0] == s, "sliders must reach the engine"
    assert eng.sampling == SamplingParams(), "engine default must be restored"
    assert eng.calls[0].params["temperature"] == 1.1


def test_synthesis_flags_unfinished_chunks(tmp_path):
    rt = ready_runtime(tmp_path, FakeEngine(finished=False))
    rt.load()
    o = run(rt, job(), tmp_path / "o")[-1]
    assert o.unfinished_chunks == (1, 2)[: o.chunk_count]
    assert "Max frames" in R.success_banner(o)


def test_synthesis_requires_loaded_engine(tmp_path):
    rt = ready_runtime(tmp_path)
    with pytest.raises(L.UserFacingError):
        list(L.iter_synthesis(rt, job(), tmp_path / "o"))


def test_synthesis_rejects_blocked_text(loaded, tmp_path):
    rt, _ = loaded
    bad = L.SynthesisJob(L.plan_text("", None), None, None, 1, L.DEFAULTS, "compact")
    with pytest.raises(L.UserFacingError):
        list(L.iter_synthesis(rt, bad, tmp_path / "o"))


def test_synthesis_releases_lock_and_restores_on_engine_error(tmp_path):
    eng = FakeEngine(fail_on=1)
    rt = ready_runtime(tmp_path, eng)
    rt.load()
    with pytest.raises(RuntimeError):
        list(L.iter_synthesis(rt, job(), tmp_path / "o"))
    assert eng.sampling == SamplingParams() and rt.generate_lock.acquire(blocking=False)
    rt.generate_lock.release()


def test_synthesis_rejects_empty_audio(tmp_path):
    rt = ready_runtime(tmp_path, FakeEngine(n=0))
    rt.load()
    with pytest.raises(L.UserFacingError):
        list(L.iter_synthesis(rt, job(), tmp_path / "o"))


def test_concurrent_generation_refused(loaded, tmp_path):
    rt, _ = loaded
    assert rt.generate_lock.acquire(blocking=False)
    try:
        with pytest.raises(L.UserFacingError):
            list(L.iter_synthesis(rt, job(), tmp_path / "o"))
    finally:
        rt.generate_lock.release()


def test_unique_output_path_never_overwrites(tmp_path):
    a = L.unique_output_path(tmp_path)
    a.write_bytes(b"x")
    b = L.unique_output_path(tmp_path)
    assert a != b and b.parent == a.parent


def test_recent_outputs_listing(tmp_path):
    (tmp_path / "other.txt").write_text("x")
    sf.write(tmp_path / "parsvoice_1.wav", np.zeros(2400, np.float32), 24000)
    (tmp_path / "parsvoice_2.wav").write_bytes(b"not audio")
    files = L.list_recent_outputs(tmp_path)
    assert {f.name for f in files} == {"parsvoice_1.wav", "parsvoice_2.wav"}
    assert any(f.seconds is None for f in files)


# ----------------------------------------------------------------------------- gating / render
def test_generation_blockers():
    ready = L.EngineStatus("ready", "", "")
    plan = L.plan_text("سلام", None)
    assert L.generation_blockers(ready, plan, True) == []
    assert L.generation_blockers(L.LOADING_STATUS, plan, True)
    assert L.generation_blockers(ready, L.plan_text("", None), True)
    assert L.generation_blockers(ready, plan, False)


def test_render_escapes_untrusted_strings():
    evil = '<img src=x onerror=alert(1)>'
    err = R.error_card(L.UserFacingError(evil, evil, evil))
    assert "<img" not in err
    o = L.SynthesisOutcome(Path("/tmp/" + evil), np.zeros(10), 24000, 1.0, 1.0, 1.0, 1, 1, {}, "compact", False, None, (), (evil,))
    assert "<img" not in R.success_banner(o) + R.metrics_tiles(o)
    assert "<img" not in R.recent_outputs([L.OutputFile(evil, 10, 0.0, None)])
    assert "<img" not in R.preview_html(L.TextPlan(5, "x", (evil,), (evil,), (), False, ()))


def test_persian_digits_and_no_fabricated_metrics():
    assert R.fa("12.5") == "۱۲٫۵"
    o = L.SynthesisOutcome(Path("a.wav"), np.zeros(10), 24000, 2.0, 1.0, 1.5, 1, 1, {}, "compact", False, None, (), ())
    html = R.metrics_tiles(o)
    assert "VRAM" not in html, "peak VRAM tile only appears when the engine reported it"
    assert "ضریب RTF" in html and "۰٫۵۰" in html


def test_status_card_gpu_only_when_available():
    st = L.EngineStatus("ready_to_load", "t", "m")
    assert "GPU: اطلاعاتی" in R.status_card(st, None, True)
    assert "RTX" in R.status_card(st, {"name": "RTX 4060", "vram_mb": 8188}, True)
    assert "در حال بررسی" in R.status_card(st, None, False)


def test_gpu_summary():
    assert L.gpu_summary({}) is None and L.gpu_summary(None) is None
    assert L.gpu_summary({"torch_cuda": {"torch_installed": True, "cuda_available": False}}) is None
    g = L.gpu_summary({"torch_cuda": {"device_name": "X", "total_vram_mb": 100}, "nvidia_smi": {"driver": "1"}})
    assert g["name"] == "X" and g["driver"] == "1"


def test_ui_package_has_no_gate_bypasses():
    src = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "src/parsvoice/ui").glob("*.py"))
    src += (ROOT / "app.py").read_text(encoding="utf-8")
    for forbidden in ("share=True", "0.0.0.0", "commercial_ok=True", "commercial_ok = True", "trust_remote_code=True",
                      "remote_code_reviewed_at =", "remote_code_reviewed_at=", "allowed_paths", "GoogleFont", "fonts.googleapis"):
        assert forbidden not in src, forbidden
