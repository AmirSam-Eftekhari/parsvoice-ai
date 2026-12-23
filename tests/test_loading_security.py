"""Regression tests for pinned-revision propagation and loading safety (Audio8 adapter + eval tools).

Nothing here downloads weights, imports torch/transformers for real, or runs the remote model.
Real-library calls are replaced by recording fakes; the upstream ``_codec_path`` logic is exercised
through a verbatim excerpt (tests/fixtures) so the original defect and the fix are both demonstrated.
"""
import ast
import hashlib
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from parsvoice.audit import check_load_calls
from parsvoice.engines.audio8 import (
    Audio8PersianEngine, Revisions, SnapshotValidationError, TransformersBackend, install_cached_file_guard,
    load_reviewed_hashes, resolve_snapshot, validate_reference_audio, validate_snapshot,
)
from parsvoice.engines.base import EngineNotAvailableError, SynthesisRequest
from parsvoice.eval import tools
from parsvoice.eval.wavio import write_wav

ROOT = Path(__file__).resolve().parents[1]
REPO = "ArminRahimi/Audio8-TTS-Persian"
SHA = "ef86d9470f4615245609c00e42a2d4e3ad95f74a"
REVIEWED = Revisions(REPO, SHA, "7daf6d845b266b63c7ec1192ebd8baf16fa16f79", "2026-12-17")  # synthetic sign-off, tests only

CODE_OK = "import torch\nstate = torch.load(p, map_location='cpu', weights_only=True)\n"
CONFIG = {"codec_filename": "codec.pth",
          "auto_map": {"AutoConfig": "configuration_x.XConfig", "AutoModel": "modeling_x.XModel"}}


def make_snapshot(tmp_path, *, name=SHA, config=None, extra=None, code=None):
    snap = tmp_path / "snapshots" / name
    snap.mkdir(parents=True)
    (snap / "config.json").write_text(json.dumps(CONFIG if config is None else config))
    (snap / "codec.pth").write_bytes(b"codec")
    (snap / "model.safetensors").write_bytes(b"w")
    for mod in ("configuration_x", "modeling_x"):
        (snap / f"{mod}.py").write_text(code or CODE_OK)
    (snap / "tokenizer_config.json").write_text(json.dumps({"auto_map": {"AutoTokenizer": [None, None]}}))
    for rel, content in (extra or {}).items():
        (snap / rel).parent.mkdir(parents=True, exist_ok=True)
        (snap / rel).write_bytes(content if isinstance(content, bytes) else content.encode())
    return snap


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------- pinned revision reaches resolution
def test_resolve_snapshot_passes_pinned_revision_and_blocks_pickle_formats(tmp_path):
    snap = make_snapshot(tmp_path)
    calls = []

    def downloader(**kw):
        calls.append(kw)
        return str(snap)

    assert resolve_snapshot(REPO, SHA, local_files_only=True, cache_dir="C:/c", downloader=downloader) == snap
    kw = calls[0]
    assert kw["repo_id"] == REPO and kw["revision"] == SHA and kw["local_files_only"] is True
    assert kw["cache_dir"] == "C:/c"
    assert {"*.bin", "*.pt", "*.pkl", "*.pickle", "*.ckpt", "*.npy", "*.npz", "*.joblib"} <= set(kw["ignore_patterns"])
    assert "*.pth" not in kw["ignore_patterns"]  # codec.pth must still be fetched


@pytest.mark.parametrize("bad", ["main", "refs/pr/1", "ef86d94", "", "G" * 40, SHA.upper()])
def test_resolve_snapshot_rejects_non_sha_revisions(bad):
    with pytest.raises(SnapshotValidationError):
        resolve_snapshot(REPO, bad, local_files_only=True, downloader=lambda **k: "x")


def test_resolve_snapshot_rejects_directory_for_another_commit(tmp_path):
    other = make_snapshot(tmp_path, name="a" * 40)
    with pytest.raises(SnapshotValidationError, match="does not match"):
        resolve_snapshot(REPO, SHA, local_files_only=True, downloader=lambda **k: str(other))


# --------------------------------------------------------------------- upstream _codec_path: defect and fix
# sha256 of the excerpt: ArkttsModel._codec_path, modeling_arktts.py lines 739-747 at revision ef86d9470f4615245609c00e42a2d4e3ad95f74a
# (taken from the review copy supplied with the project; the full file hashes to
# b320b6c8... in reviews/audio8/report.json).
EXCERPT_SHA256 = "1b5d34a3c7a994adb0c66f78a5ebb65a44b9b735fe130bef5af430d5ddca691b"


def _upstream_codec_path(config, cached_file):
    """Verbatim excerpt of ArkttsModel._codec_path at the pinned revision (see fixtures/)."""
    src = (ROOT / "tests/fixtures/upstream_codec_path_excerpt.txt").read_text("utf-8")
    assert hashlib.sha256(src.encode()).hexdigest() == EXCERPT_SHA256, "fixture was edited"
    ns = {"Path": Path, "cached_file": cached_file}
    exec(compile("class M:\n" + src, "upstream_excerpt", "exec"), ns)  # noqa: S102 - test-only, verbatim excerpt
    m = ns["M"]()
    m.config = config
    return m._codec_path()


def test_fixture_is_the_upstream_codec_path():
    src = (ROOT / "tests/fixtures/upstream_codec_path_excerpt.txt").read_text("utf-8")
    assert "def _codec_path" in src and "cached_file(" in src
    assert "revision" not in src, "the upstream lookup passes no revision (the defect this patch works around)"


def test_defect_characterisation_repo_id_lookup_has_no_revision():
    seen = []
    cfg = types.SimpleNamespace(_name_or_path=REPO, codec_filename="codec.pth")

    def fake_cached_file(*a, **kw):
        seen.append((a, kw))
        return "downloaded-from-main/codec.pth"

    _upstream_codec_path(cfg, fake_cached_file)
    assert seen and "revision" not in seen[0][1]  # => hub default branch 'main'


def test_fix_local_snapshot_never_calls_cached_file(tmp_path):
    snap = make_snapshot(tmp_path)
    cfg = types.SimpleNamespace(_name_or_path=str(snap), codec_filename="codec.pth")  # what transformers sets
    out = _upstream_codec_path(cfg, lambda *a, **k: pytest.fail("hub lookup attempted"))
    assert Path(out) == snap / "codec.pth"


# --------------------------------------------------------------------- backend load orchestration (fakes)
class FakeModel:
    def eval(self): return self
    def to(self, device): return self


@pytest.fixture
def fake_libs(monkeypatch, tmp_path):
    """Fake torch/transformers + a fake 'remote module' that owns a cached_file attribute."""
    rec = {"processor": [], "model": [], "cached": []}
    remote = types.ModuleType("transformers_modules.fake_snapshot.modeling_x")
    remote.cached_file = lambda *a, **k: rec["cached"].append((a, k)) or "ok"
    monkeypatch.setitem(sys.modules, remote.__name__, remote)
    FakeModel.__module__ = remote.__name__

    torch = types.ModuleType("torch")
    torch.bfloat16, torch.float32 = "bf16", "f32"
    torch.cuda = types.SimpleNamespace(is_available=lambda: True)
    tf = types.ModuleType("transformers")
    tf.__version__ = "4.57.6"
    tf.AutoProcessor = types.SimpleNamespace(
        from_pretrained=lambda *a, **k: rec["processor"].append((a, k)) or "proc")
    tf.AutoModel = types.SimpleNamespace(
        from_pretrained=lambda *a, **k: rec["model"].append((a, k)) or FakeModel())
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", tf)
    snap = make_snapshot(tmp_path)
    report = tmp_path / "review-report.json"
    files = [
        {"path": p.name, "sha256": sha(p), "bytes": p.stat().st_size}
        for p in sorted(snap.glob("*.py"))
    ]
    report.write_text(json.dumps({"revision": SHA, "files": files}), "utf-8")
    rec["snap"], rec["remote"], rec["report"] = snap, remote, report
    return rec


def test_backend_loads_everything_from_the_local_pinned_snapshot(fake_libs):
    dl = []
    b = TransformersBackend(
        REVIEWED, reviewed_report=fake_libs["report"],
        downloader=lambda **kw: dl.append(kw) or str(fake_libs["snap"])
    )
    info = b.load()
    assert dl[0]["revision"] == SHA and dl[0]["repo_id"] == REPO
    snap = str(fake_libs["snap"])
    for kind in ("processor", "model"):
        (args, kw), = fake_libs[kind]
        assert args == (snap,), "must load from the local snapshot dir, never from the repo id"
        assert kw["trust_remote_code"] is True and kw["local_files_only"] is True
        assert "revision" not in kw
    assert fake_libs["model"][0][1]["use_safetensors"] is True
    assert info["model_revision"] == SHA and info["snapshot_dir"] == snap
    assert info["cached_file_guard_installed"] is True and info["code_hashes_verified"] is True


def test_backend_refuses_missing_reviewed_hash_report_before_loading(fake_libs):
    downloads = []
    backend = TransformersBackend(
        REVIEWED,
        downloader=lambda **kw: downloads.append(kw) or str(fake_libs["snap"])
    )
    with pytest.raises(EngineNotAvailableError, match="reviewed_report is required"):
        backend.load()

    assert downloads == []
    assert fake_libs["processor"] == []
    assert fake_libs["model"] == []


def test_backend_never_passes_repo_id_to_any_from_pretrained(fake_libs):
    TransformersBackend(
        REVIEWED, reviewed_report=fake_libs["report"],
        downloader=lambda **kw: str(fake_libs["snap"])
    ).load()
    for kind in ("processor", "model"):
        assert REPO not in fake_libs[kind][0][0]


def test_cached_file_guard_blocks_unpinned_and_allows_snapshot_only(fake_libs):
    TransformersBackend(
        REVIEWED, reviewed_report=fake_libs["report"],
        downloader=lambda **kw: str(fake_libs["snap"])
    ).load()
    guarded = fake_libs["remote"].cached_file
    with pytest.raises(RuntimeError, match="blocked unpinned hub lookup"):
        guarded(REPO, "codec.pth")
    with pytest.raises(RuntimeError):
        guarded(REPO, "codec.pth", revision="main")
    assert guarded(str(fake_libs["snap"]), "codec.pth") == "ok"
    assert fake_libs["cached"][-1][1]["local_files_only"] is True


def test_guard_reports_false_when_module_has_no_cached_file():
    class Plain: pass
    assert install_cached_file_guard(Plain(), Path(".")) is False


def test_backend_binds_executed_code_to_reviewed_hashes(fake_libs, tmp_path):
    snap = fake_libs["snap"]
    files = [{"path": p.name, "sha256": sha(p), "bytes": 1} for p in snap.glob("*.py")]
    rpt = tmp_path / "report.json"
    rpt.write_text(json.dumps({"revision": SHA, "files": files}))
    info = TransformersBackend(REVIEWED, reviewed_report=rpt,
                               downloader=lambda **kw: str(snap)).load()
    assert info["code_hashes_verified"] is True
    (snap / "modeling_x.py").write_text(CODE_OK + "# tampered\n")
    with pytest.raises(SnapshotValidationError, match="differs from the reviewed bytes"):
        TransformersBackend(REVIEWED, reviewed_report=rpt, downloader=lambda **kw: str(snap)).load()


def test_backend_refuses_unreviewed_or_unpinned_revisions(fake_libs):
    dl = lambda **kw: str(fake_libs["snap"])  # noqa: E731
    with pytest.raises(EngineNotAvailableError, match="reviewed"):
        TransformersBackend(Revisions(REPO, SHA, None, None), downloader=dl).load()
    with pytest.raises(EngineNotAvailableError, match="40-hex"):
        TransformersBackend(Revisions(REPO, "main", None, "2026-12-17"), downloader=dl).load()
    assert fake_libs["model"] == [] and fake_libs["processor"] == []


def test_backend_rejects_wrong_transformers_version(fake_libs):
    sys.modules["transformers"].__version__ = "5.1.0"
    with pytest.raises(EngineNotAvailableError, match="outside the range"):
        TransformersBackend(
            REVIEWED, reviewed_report=fake_libs["report"],
            downloader=lambda **kw: str(fake_libs["snap"])
        ).load()


# --------------------------------------------------------------------- snapshot validation
def test_validate_snapshot_accepts_a_clean_snapshot(tmp_path):
    info = validate_snapshot(make_snapshot(tmp_path), SHA)
    assert info["codec_filename"] == "codec.pth" and info["unsafe_load_findings"] == 0


@pytest.mark.parametrize("codec", ["../codec.pth", "/etc/x.pth", "C:\\x.pth", "a/b.pth", "a\\b.pth", "..", "", " c.pth", 5])
def test_validate_snapshot_rejects_unsafe_codec_filename(tmp_path, codec):
    with pytest.raises(SnapshotValidationError, match="codec_filename"):
        validate_snapshot(make_snapshot(tmp_path, config={**CONFIG, "codec_filename": codec}), SHA)


def test_validate_snapshot_requires_codec_present(tmp_path):
    s = make_snapshot(tmp_path)
    (s / "codec.pth").unlink()
    with pytest.raises(SnapshotValidationError, match="missing"):
        validate_snapshot(s, SHA)


@pytest.mark.parametrize("ref", ["other/repo--modeling_x.XModel", "missing_module.Cls", "../modeling_x.XModel"])
def test_validate_snapshot_rejects_external_or_missing_auto_map_targets(tmp_path, ref):
    cfg = {**CONFIG, "auto_map": {"AutoModel": ref}}
    with pytest.raises(SnapshotValidationError, match="auto_map"):
        validate_snapshot(make_snapshot(tmp_path, config=cfg), SHA)


def test_validate_snapshot_rejects_auto_map_in_other_json_files(tmp_path):
    s = make_snapshot(tmp_path)
    (s / "tokenizer_config.json").write_text(json.dumps({"auto_map": {"AutoTokenizer": ["evil/repo--tok.Tok", None]}}))
    with pytest.raises(SnapshotValidationError, match="another repository"):
        validate_snapshot(s, SHA)


@pytest.mark.parametrize("bad", ["pytorch_model.bin", "w.pt", "x.pkl", "x.pickle", "x.ckpt", "ref.npy", "a.npz", "o.joblib", "sub/y.bin"])
def test_validate_snapshot_rejects_pickle_capable_files(tmp_path, bad):
    with pytest.raises(SnapshotValidationError, match="pickle-capable"):
        validate_snapshot(make_snapshot(tmp_path, extra={bad: b"x"}), SHA)


def test_validate_snapshot_rejects_stray_pth(tmp_path):
    with pytest.raises(SnapshotValidationError, match="other than the configured codec"):
        validate_snapshot(make_snapshot(tmp_path, extra={"other.pth": b"x"}), SHA)


@pytest.mark.parametrize("code", [
    "import torch\nx = torch.load(p, map_location='cpu')\n",
    "import torch\nx = torch.load(p, weights_only=False)\n",
    "import torch\nx = torch.load(p, weights_only=flag)\n",
    "import numpy as np\nx = np.load(p, allow_pickle=True)\n",
])
def test_validate_snapshot_rejects_unsafe_loads_in_remote_code(tmp_path, code):
    with pytest.raises(SnapshotValidationError, match="unsafe load"):
        validate_snapshot(make_snapshot(tmp_path, code=code), SHA)


def test_validate_snapshot_rejects_wrong_directory_name(tmp_path):
    with pytest.raises(SnapshotValidationError, match="!= pinned"):
        validate_snapshot(make_snapshot(tmp_path, name="b" * 40), SHA)


def test_reviewed_hash_binding_detects_extra_missing_and_changed_files(tmp_path):
    s = make_snapshot(tmp_path)
    good = {p.name: sha(p) for p in s.glob("*.py")}
    assert validate_snapshot(s, SHA, expected_hashes=good)["code_hashes_verified"] is True
    with pytest.raises(SnapshotValidationError, match="not in the reviewed list"):
        validate_snapshot(s, SHA, expected_hashes={"modeling_x.py": good["modeling_x.py"]})
    with pytest.raises(SnapshotValidationError, match="missing from snapshot"):
        validate_snapshot(s, SHA, expected_hashes={**good, "gone.py": "0" * 64})
    with pytest.raises(SnapshotValidationError, match="differs"):
        validate_snapshot(s, SHA, expected_hashes={**good, "modeling_x.py": "0" * 64})


def test_load_reviewed_hashes_normalises_windows_paths_and_checks_revision(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"revision": SHA, "files": [{"path": "samples\\README.md", "sha256": "a" * 64}]}))
    assert load_reviewed_hashes(f, SHA) == {"samples/README.md": "a" * 64}
    with pytest.raises(SnapshotValidationError, match="not"):
        load_reviewed_hashes(f, "c" * 40)


def test_load_reviewed_hashes_rejects_malformed_json(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{invalid", "utf-8")
    with pytest.raises(SnapshotValidationError, match="cannot read"):
        load_reviewed_hashes(f, SHA)


@pytest.mark.parametrize("payload, message", [
    ([], "JSON object"),
    ({"revision": SHA, "files": []}, "non-empty files list"),
    ({"revision": SHA, "files": ["bad"]}, "invalid entry"),
    ({"revision": SHA, "files": [{"path": "", "sha256": "a" * 64}]}, "non-empty string"),
    ({"revision": SHA, "files": [{"path": "../escape.py", "sha256": "a" * 64}]}, "unsafe path"),
    ({"revision": SHA, "files": [{"path": "C:/escape.py", "sha256": "a" * 64}]}, "unsafe path"),
    ({"revision": SHA, "files": [{"path": "model.py", "sha256": "bad"}]}, "invalid SHA-256"),
    ({"revision": SHA, "files": [
        {"path": "model.py", "sha256": "a" * 64},
        {"path": "model.py", "sha256": "b" * 64},
    ]}, "duplicate path"),
    ({"revision": SHA, "files": [
        {"path": "folder\\model.py", "sha256": "a" * 64},
        {"path": "folder/model.py", "sha256": "b" * 64},
    ]}, "duplicate path"),
])
def test_load_reviewed_hashes_rejects_invalid_entries(tmp_path, payload, message):
    f = tmp_path / "invalid.json"
    f.write_text(json.dumps(payload), "utf-8")
    with pytest.raises(SnapshotValidationError, match=message):
        load_reviewed_hashes(f, SHA)

# --------------------------------------------------------------------- unsafe-load checker
def test_check_load_calls_rules():
    assert check_load_calls(CODE_OK) == []
    assert check_load_calls("import numpy as np\nnp.load(p)\nnp.load(p, allow_pickle=False)\n") == []
    kinds = [f.name for f in check_load_calls("import torch, numpy\ntorch.load(a)\nnumpy.load(a, allow_pickle=True)\n")]
    assert kinds == ["torch.load", "numpy.load"]


# --------------------------------------------------------------------- reference audio / local paths
def test_reference_audio_validation(tmp_path):
    ok = tmp_path / "r.WAV"
    write_wav(ok, np.zeros(100), 24000)
    assert validate_reference_audio(ok) == ok
    for bad in ("https://x.org/a.wav", tmp_path, tmp_path / "missing.wav"):
        with pytest.raises(ValueError):
            validate_reference_audio(bad)
    npy = tmp_path / "codes.npy"
    npy.write_bytes(b"x")
    with pytest.raises(ValueError, match="must be one of"):
        validate_reference_audio(npy)


def test_adapter_never_passes_reference_codes_or_npy(tmp_path):
    seen = {}

    class B:
        def load(self): return {}
        def unload(self): pass
        def generate(self, *a, **k):
            seen["a"], seen["k"] = a, k
            return {"audio": np.zeros(10, np.float32), "sample_rate": 24000, "generation_seconds": 0.0}

    wav = tmp_path / "r.wav"
    write_wav(wav, np.zeros(100), 24000)
    Audio8PersianEngine(B()).synthesize(SynthesisRequest("سلام", wav, "متن"))
    assert "reference_codes" not in seen["k"] and all("codes" not in str(x) for x in seen["a"])


# --------------------------------------------------------------------- eval tools: ECAPA + Whisper revisions
def test_ecapa_is_disabled_by_default():
    assert tools.ECAPA_REVIEW_COMPLETE is False
    with pytest.raises(tools.EvalToolDisabledError):
        tools.load_ecapa_embedder("a" * 40)
    assert "DISABLED" in tools.EVAL_TOOLS[tools.ECAPA_SOURCE]["status"]


@pytest.fixture
def fake_speechbrain(monkeypatch):
    rec = {}
    sb = types.ModuleType("speechbrain")
    inf = types.ModuleType("speechbrain.inference")
    spk = types.ModuleType("speechbrain.inference.speaker")
    utl = types.ModuleType("speechbrain.utils")
    fet = types.ModuleType("speechbrain.utils.fetching")

    class FetchConfig:
        def __init__(self, revision=None, allow_network=True, **_):
            self.revision, self.allow_network = revision, allow_network

    class EncoderClassifier:
        @classmethod
        def from_hparams(cls, **kw):
            rec.update(kw)
            return cls()

    fet.FetchConfig, spk.EncoderClassifier = FetchConfig, EncoderClassifier
    torch = types.ModuleType("torch")
    for name, mod in (("speechbrain", sb), ("speechbrain.inference", inf), ("speechbrain.inference.speaker", spk),
                      ("speechbrain.utils", utl), ("speechbrain.utils.fetching", fet), ("torch", torch)):
        monkeypatch.setitem(sys.modules, name, mod)
    return rec


def test_ecapa_revision_reaches_the_speechbrain_fetch_config(monkeypatch, fake_speechbrain):
    monkeypatch.setattr(tools, "ECAPA_REVIEW_COMPLETE", True)  # simulate a completed review
    tools.load_ecapa_embedder("d" * 40, local_files_only=True)
    fc = fake_speechbrain["fetch_config"]
    assert fc.revision == "d" * 40 and fc.allow_network is False
    assert fake_speechbrain["source"] == tools.ECAPA_SOURCE
    assert "revision" not in fake_speechbrain, "a bare revision= kwarg is not a fetch option in SpeechBrain 1.1.x"
    tools.load_ecapa_embedder("d" * 40)
    assert fake_speechbrain["fetch_config"].allow_network is True


@pytest.mark.parametrize("bad", [None, "", "main", "abc123", "Z" * 40])
def test_ecapa_and_whisper_refuse_branch_names(monkeypatch, bad):
    monkeypatch.setattr(tools, "ECAPA_REVIEW_COMPLETE", True)
    with pytest.raises(ValueError, match="40-hex"):
        tools.load_ecapa_embedder(bad)
    with pytest.raises(ValueError, match="40-hex"):
        tools.load_whisper_asr(bad)


def test_whisper_revision_and_safetensors_reach_pipeline(monkeypatch):
    seen = {}
    torch = types.ModuleType("torch")
    torch.float16 = torch.float32 = "f"
    tf = types.ModuleType("transformers")
    tf.pipeline = lambda *a, **k: seen.update(args=a, kw=k) or (lambda *x, **y: {"text": ""})
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", tf)
    tools.load_whisper_asr("e" * 40)
    assert seen["kw"]["revision"] == "e" * 40 and seen["kw"]["model_kwargs"] == {"use_safetensors": True}


# --------------------------------------------------------------------- repo-wide static guarantees
def _py_files():
    return [p for d in ("src", "scripts") for p in (ROOT / d).rglob("*.py")]


def test_repo_has_no_unsafe_deserialisation_calls():
    banned = {"torch.load", "np.load", "numpy.load", "pickle.load", "pickle.loads", "eval", "exec", "os.system"}
    hits = []
    for p in _py_files():
        if p.name == "code_scan.py":  # lists these names as data
            continue
        for node in ast.walk(ast.parse(p.read_text("utf-8"))):
            if isinstance(node, ast.Call):
                n = node.func
                parts = []
                while isinstance(n, ast.Attribute):
                    parts.append(n.attr)
                    n = n.value
                if not isinstance(n, ast.Name):
                    continue  # e.g. model.eval().to(...): a method call, not the builtin
                parts.append(n.id)
                name = ".".join(reversed(parts))
                if name in banned:
                    hits.append(f"{p.relative_to(ROOT)}:{node.lineno} {name}")
    assert hits == []


def test_trust_remote_code_only_in_the_isolated_adapter():
    allowed = {"src/parsvoice/engines/audio8.py"}
    users = {p.relative_to(ROOT).as_posix() for p in _py_files()
             if any(isinstance(k, ast.keyword) and k.arg == "trust_remote_code"
                    for k in ast.walk(ast.parse(p.read_text("utf-8"))))}
    assert users <= allowed


def test_no_unpinned_hub_loading_calls_outside_known_loaders():
    """from_pretrained/from_hparams/pipeline may only appear in the loaders reviewed in this patch."""
    allowed = {"src/parsvoice/engines/audio8.py", "src/parsvoice/eval/tools.py",
               "scripts/review_remote_code.py"}  # the review script downloads code files at the pinned revision
    review = (ROOT / "scripts/review_remote_code.py").read_text("utf-8")
    assert "revision=rev[\"model_revision\"]" in review
    for p in _py_files():
        rel = p.relative_to(ROOT).as_posix()
        text = p.read_text("utf-8")
        for token in ("from_pretrained(", "from_hparams(", "snapshot_download(", "hf_hub_download(", "cached_file("):
            if token in text and rel not in allowed:
                pytest.fail(f"{token} in {rel}")
    assert "revision" in (ROOT / "src/parsvoice/eval/tools.py").read_text("utf-8")

def test_backend_fails_closed_when_cached_file_guard_cannot_be_installed(fake_libs):
    del fake_libs["remote"].cached_file
    backend = TransformersBackend(
        REVIEWED, reviewed_report=fake_libs["report"],
        downloader=lambda **kw: str(fake_libs["snap"])
    )
    with pytest.raises(EngineNotAvailableError, match="cached_file guard"):
        backend.load()
