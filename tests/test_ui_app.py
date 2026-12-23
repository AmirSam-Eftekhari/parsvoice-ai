"""Gradio-level tests (skipped when the optional ``app`` extra is not installed). Fake engine only."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

gr = pytest.importorskip("gradio")

from parsvoice.ui import logic as L  # noqa: E402
from parsvoice.ui.studio import build_studio, supported  # noqa: E402
from test_ui_logic import FakeEngine  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def studio(tmp_path, monkeypatch):
    rt = L.EngineRuntime(tmp_path, engine_factory=FakeEngine)
    monkeypatch.setattr(L, "gate_status", lambda p: L.EngineStatus("ready_to_load", "t", "m"))
    s, demo = build_studio(tmp_path, runtime=rt, output_dir=tmp_path / "outputs")
    return s, demo, rt


def test_ui_builds(studio):
    _, demo, _ = studio
    assert isinstance(demo, gr.Blocks)


def test_launch_is_local_only(studio, monkeypatch):
    s, demo, _ = studio
    seen = {}
    monkeypatch.setattr(demo, "launch", lambda **kw: seen.update(kw))
    s.launch(demo, port=1234, inbrowser=False)
    assert seen["share"] is False and seen["server_name"] == "127.0.0.1"
    with pytest.raises(ValueError):
        s.launch(demo, host="0.0.0.0")


def test_css_head_theme_placed_for_installed_gradio(studio):
    s, _, _ = studio
    in_launch = "css" in supported(gr.Blocks.launch, css=1)
    assert bool(s._launch_extra) == in_launch


def test_cli_rejects_public_host():
    sys.path.insert(0, str(ROOT))
    import app
    with pytest.raises(SystemExit):
        app.main(["--host", "0.0.0.0"])


def test_generate_disabled_then_enabled_flow(studio):
    s, _, rt = studio
    ready = lambda: s._gate_view(rt.status(), "سلام دنیا", "compact", True)[0]["interactive"]
    assert ready() is False                       # engine not loaded
    list(s.load_engine("سلام دنیا", "compact", True))
    assert ready() is True
    assert s._gate_view(rt.status(), "", "compact", True)[0]["interactive"] is False
    assert s._gate_view(rt.status(), "سلام", "compact", False)[0]["interactive"] is False


def test_load_engine_yields_loading_then_ready(studio):
    s, _, rt = studio
    first, last = list(s.load_engine("", "compact", True))[0], list(s.load_engine("", "compact", True))[-1]
    assert "pv-s-loading" in first[0] and "pv-s-ready" in last[0]


def test_generate_end_to_end_with_fake_engine(studio, tmp_path):
    s, _, rt = studio
    list(s.load_engine("", "compact", True))
    ev = list(s.generate("سلام دنیا. این آزمایش است.", "compact", None, "", "", 5, 0.9, 0.9, 50, 300, ))
    assert "pv-busy" in ev[0][0]
    final = ev[-1]
    assert "pv-done" in final[0] and final[1]["visible"] is True
    sr, audio = final[2]
    assert sr == 24000 and audio.dtype == np.int16
    assert Path(final[4]).parent == (tmp_path / "outputs").resolve() and Path(final[4]).is_file()


def test_generate_errors_are_cards_not_exceptions(studio):
    s, _, rt = studio
    # engine not loaded
    out = list(s.generate("سلام", "compact", None, "", "", 1, 0.9, 0.9, 50, 300))[-1]
    assert "pv-error" in out[0]
    list(s.load_engine("", "compact", True))
    for args in [("", "compact", None, "", "", 1, 0.9, 0.9, 50, 300),            # empty text
                 ("سلام", "compact", None, "", "", 1, 9.0, 0.9, 50, 300),         # temperature out of range
                 ("سلام", "compact", None, "", "", -4, 0.9, 0.9, 50, 300),        # bad seed
                 ("سلام", "compact", "/nonexistent/ref.wav", "t", "{}", 1, 0.9, 0.9, 50, 300)]:  # bad reference
        assert "pv-error" in list(s.generate(*args))[-1][0]


def test_reference_handler_updates_state(studio):
    s, _, _ = studio
    html, ready, gen, gate = s.on_reference(None, "", "", "سلام", "compact")
    assert ready is True and "pv-checks" in html
    _, ready, _, _ = s.on_reference("/nonexistent/x.wav", "", "", "سلام", "compact")
    assert ready is False


def test_defaults_come_from_engine_not_hardcoded(studio):
    s, _, _ = studio
    assert s.reset_sampling() == (L.DEFAULTS.temperature, L.DEFAULTS.top_p, L.DEFAULTS.top_k, L.DEFAULTS.max_frames)
    assert 0 <= s.random_seed() <= L.SEED_MAX
