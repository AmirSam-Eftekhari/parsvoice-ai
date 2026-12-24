"""EXPERIMENTAL Audio8-TTS-Persian adapter.

* Not production-eligible: ``license.commercial_ok`` stays ``None`` until every item in
  docs/LICENSE_AUDIT.md is closed. ``require_commercial_ok`` therefore rejects it.
* Does not bundle, copy or redistribute any weights; weights are fetched by the user
  from the model's own repository, at an exact pinned revision.
* The Hugging Face backend uses ``trust_remote_code=True``. It refuses to load unless
  the model revision is pinned AND a human has recorded a code review
  (``remote_code_reviewed_at`` in envs/audio8/revisions.json).

The generation call pattern follows the public Audio8-Persian-TTS inference script
(Apache-2.0, github.com/ard9/Audio8-Persian-TTS, scripts/synthesize.py + src/fa_tools.py).
It has been checked against a FAKE backend only; it has not yet been run against the
real model by us.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass

import numpy as np
import soundfile as sf
from pathlib import Path
from typing import Any, Optional, Protocol

from ..audit.code_scan import check_load_calls
from .base import (
    EngineLicense,
    EngineNotAvailableError,
    SynthesisRequest,
    SynthesisResult,
    TTSEngine,
)

ZWNJ = "\u200c"
MAX_CHUNK_CHARS = 150  # model card: keep each input under ~150 characters
TRANSFORMERS_RANGE = ((4, 57, 0), (5, 0, 0))  # >=4.57.0,<5 (upstream requirement)

AUDIO8_LICENSE = EngineLicense(
    weights="Apache-2.0 (ArminRahimi/Audio8-TTS-Persian card, derivative of Audio8 TTS Preview 0.6B)",
    code="Apache-2.0 (Edge0-AI/Audio8_TTS and ard9/Audio8-Persian-TTS LICENSE files read; "
         "HF remote-code files statically reviewed at pinned revision; see reviews/audio8/report.json)",
    data="Persian fine-tune: Mana-TTS + GPTInformal-Persian, CC0-1.0 (verified). Base model SFT data: "
         "'cleaned Emilia and YODAS2 plus a private collection' (arXiv 2610.14776); the original Emilia "
         "release is CC BY-NC 4.0 and the paper does not say which Emilia subset was used -> UNRESOLVED",
    commercial_ok=None,
    verified_on="2026-12-16",
    sources=(
        "https://github.com/Edge0-AI/Audio8_TTS",
        "https://github.com/ard9/Audio8-Persian-TTS",
        "https://huggingface.co/ArminRahimi/Audio8-TTS-Persian",
        "https://arxiv.org/abs/2610.14776",
        "https://huggingface.co/datasets/amphion/Emilia-Dataset",
    ),
    notes="EXPERIMENTAL. Blocked on written clarification of base-model training data. Pinned remote-code review is recorded. Do not use in a public demo or product.",
)


def audio8_text(text: str) -> str:
    """Final text adaptation for this model: its training normalizer strips ZWNJ."""
    return text.replace(ZWNJ, "")


def parse_version(v: str) -> tuple[int, int, int]:
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", v)
    if not m:
        raise ValueError(f"unparseable version: {v!r}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def check_transformers_version(version: str) -> None:
    lo, hi = TRANSFORMERS_RANGE
    if not (lo <= parse_version(version) < hi):
        raise EngineNotAvailableError(
            f"transformers {version} is outside the range required by Audio8 (>=4.57.0,<5). "
            "Use the isolated environment in envs/audio8/."
        )


@dataclass(frozen=True)
class SamplingParams:
    temperature: float = 0.8
    top_p: float = 0.95
    top_k: int = 50
    max_frames: int = 600   # ~28 s of audio at 21.5 frames/s; 150 chars needs far less
    dtype: str = "bfloat16"


@dataclass(frozen=True)
class Revisions:
    model_repo: str
    model_revision: str | None
    code_repo_commit: str | None
    remote_code_reviewed_at: str | None

    @classmethod
    def from_file(cls, path: Path) -> "Revisions":
        d = json.loads(Path(path).read_text("utf-8"))
        return cls(d["model_repo"], d.get("model_revision"), d.get("code_repo_commit"),
                   d.get("remote_code_reviewed_at"))

    def require_ready(self) -> None:
        if not self.model_revision or not re.fullmatch(r"[0-9a-f]{40}", self.model_revision):
            raise EngineNotAvailableError(
                "model_revision must be a full 40-hex commit hash (run scripts/pin_revisions.py)")
        if not self.remote_code_reviewed_at:
            raise EngineNotAvailableError(
                "remote code has not been reviewed: run scripts/review_remote_code.py, read the "
                "files, then record remote_code_reviewed_at in envs/audio8/revisions.json")


# --------------------------------------------------------------------------------------
# Pinned-snapshot loading and validation
#
# Why this exists: the model's remote code resolves its codec checkpoint with
#   cached_file(config._name_or_path, config.codec_filename)       # no `revision` argument
# and transformers sets ``config._name_or_path`` to whatever was passed to ``from_pretrained``
# (a repo id, never the revision). Loading by repo id + ``revision=`` therefore pinned the
# weights but let ``codec.pth`` resolve from ``main``. We instead download the exact commit as a
# local snapshot, validate it, and load from that local directory (offline). The upstream code's
# own ``local.is_dir() and (local / codec_filename).is_file()`` branch then wins and no hub lookup
# happens at all.
# --------------------------------------------------------------------------------------
_SHA40 = re.compile(r"[0-9a-f]{40}")
# Pickle-capable formats are never downloaded or accepted. ``.pth`` is accepted only as the
# codec file named by config.json (upstream loads it with torch.load(weights_only=True)).
FORBIDDEN_SUFFIXES = (".bin", ".pt", ".pkl", ".pickle", ".ckpt", ".joblib", ".npy", ".npz")
SNAPSHOT_IGNORE_PATTERNS = tuple("*" + s for s in FORBIDDEN_SUFFIXES)
ALLOWED_REFERENCE_SUFFIXES = (".wav", ".flac", ".ogg")
MAX_REFERENCE_AUDIO_BYTES = 50 * 1024 * 1024
MAX_REFERENCE_AUDIO_SECONDS = 30
REFERENCE_AUDIO_READ_FRAMES = 65536


class SnapshotValidationError(EngineNotAvailableError):
    """The downloaded snapshot is not exactly what we pinned/reviewed, or is unsafe."""


def _plain_filename(name: object) -> bool:
    """True only for a bare file name: no separators, drive letters, '..', or absolute paths."""
    return (isinstance(name, str) and bool(name) and name not in (".", "..")
            and not any(c in name for c in "/\\:\x00") and name == name.strip())


def resolve_snapshot(repo: str, revision: str, *, local_files_only: bool, cache_dir=None,
                     downloader=None) -> Path:
    """Return the local directory of exactly ``revision`` (downloads it unless local_files_only).

    ``downloader`` is ``huggingface_hub.snapshot_download`` by default (injectable for tests).
    """
    if not _SHA40.fullmatch(revision or ""):
        raise SnapshotValidationError("revision must be a full 40-hex commit hash")
    if downloader is None:
        from huggingface_hub import snapshot_download as downloader  # noqa: PLC0415
    path = Path(downloader(repo_id=repo, revision=revision, local_files_only=local_files_only,
                           cache_dir=cache_dir, ignore_patterns=list(SNAPSHOT_IGNORE_PATTERNS)))
    if path.name != revision:
        raise SnapshotValidationError(
            f"snapshot directory {path.name!r} does not match pinned revision {revision!r}")
    return path


def load_reviewed_hashes(report_path: Path, expected_revision: str) -> dict[str, str]:
    """Load and strictly validate the reviewed-file manifest."""
    try:
        d = json.loads(Path(report_path).read_text("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise SnapshotValidationError(f"cannot read reviewed-files report: {e}") from e

    if not isinstance(d, dict):
        raise SnapshotValidationError("reviewed-files report must be a JSON object")
    if d.get("revision") != expected_revision:
        raise SnapshotValidationError(
            f"reviewed-files report is for revision {d.get('revision')!r}, not {expected_revision!r}")

    files = d.get("files")
    if not isinstance(files, list) or not files:
        raise SnapshotValidationError("reviewed-files report must contain a non-empty files list")

    hashes: dict[str, str] = {}
    for entry in files:
        if not isinstance(entry, dict):
            raise SnapshotValidationError("invalid entry in reviewed-files report")

        rel = entry.get("path")
        digest = entry.get("sha256")
        if not isinstance(rel, str) or not rel:
            raise SnapshotValidationError("reviewed file path must be a non-empty string")

        rel = rel.replace("\\", "/")
        parts = rel.split("/")
        if (rel.startswith("/") or ":" in rel or "\x00" in rel
                or any(part in ("", ".", "..") for part in parts)):
            raise SnapshotValidationError(f"unsafe path in reviewed-files report: {rel!r}")

        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise SnapshotValidationError(f"invalid SHA-256 for reviewed file: {rel!r}")
        if rel in hashes:
            raise SnapshotValidationError(f"duplicate path in reviewed-files report: {rel!r}")

        hashes[rel] = digest

    return hashes


def _auto_map_refs(obj) -> list[str]:
    refs: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "auto_map":
                stack = [v]
                while stack:
                    x = stack.pop()
                    if isinstance(x, dict):
                        stack.extend(x.values())
                    elif isinstance(x, (list, tuple)):
                        stack.extend(x)
                    elif isinstance(x, str):
                        refs.append(x)
            else:
                refs.extend(_auto_map_refs(v))
    elif isinstance(obj, list):
        for v in obj:
            refs.extend(_auto_map_refs(v))
    return refs


def validate_snapshot(snapshot_dir: Path, revision: str, *,
                      expected_hashes: dict[str, str] | None = None) -> dict:
    """Static checks on a downloaded snapshot. Executes nothing from it.

    Raises SnapshotValidationError on the first problem. Checks:
      * directory name == pinned revision (HF cache layout);
      * config.json parses; ``codec_filename`` is a bare file name and exists in the snapshot;
      * every ``auto_map`` entry in any top-level JSON names a module file inside this snapshot
        (no ``other/repo--module.Class`` cross-repository code);
      * no pickle-capable weight formats; ``.pth`` only as the codec;
      * every .py passes ``check_load_calls`` (torch.load keeps weights_only=True, no pickle numpy);
      * if ``expected_hashes`` is given: every .py is in the reviewed list and every reviewed file
        that exists has the reviewed sha256.
    """
    snap = Path(snapshot_dir)
    if not snap.is_dir():
        raise SnapshotValidationError(f"snapshot directory not found: {snap}")
    if snap.name != revision:
        raise SnapshotValidationError(f"snapshot directory {snap.name!r} != pinned revision {revision!r}")
    cfg_path = snap / "config.json"
    if not cfg_path.is_file():
        raise SnapshotValidationError("config.json missing from snapshot")
    try:
        cfg = json.loads(cfg_path.read_text("utf-8"))
    except ValueError as e:
        raise SnapshotValidationError(f"config.json is not valid JSON: {e}") from e

    codec = cfg.get("codec_filename", "codec.pth")
    if not _plain_filename(codec):
        raise SnapshotValidationError(f"unsafe codec_filename in config.json: {codec!r}")
    if not (snap / codec).is_file():
        raise SnapshotValidationError(f"codec checkpoint {codec!r} missing from the pinned snapshot")

    py_files = sorted(p for p in snap.rglob("*.py") if p.is_file())
    py_names = {p.relative_to(snap).as_posix() for p in py_files}
    for jf in sorted(snap.glob("*.json")):
        try:
            data = json.loads(jf.read_text("utf-8"))
        except ValueError:
            continue  # not JSON we interpret
        for ref in _auto_map_refs(data):
            if "--" in ref:
                raise SnapshotValidationError(f"{jf.name}: auto_map points to another repository: {ref!r}")
            module = ref.rsplit(".", 1)[0] if "." in ref else ref
            if not _plain_filename(module + ".py") or (module + ".py") not in py_names:
                raise SnapshotValidationError(f"{jf.name}: auto_map references {ref!r} but no top-level {module}.py exists")

    for p in snap.rglob("*"):
        if not p.is_file():
            continue
        suffix = p.suffix.lower()
        if suffix in FORBIDDEN_SUFFIXES:
            raise SnapshotValidationError(f"pickle-capable file in snapshot: {p.relative_to(snap).as_posix()}")
        if suffix == ".pth" and p.relative_to(snap).as_posix() != codec:
            raise SnapshotValidationError(f".pth file other than the configured codec: {p.relative_to(snap).as_posix()}")

    unsafe = []
    for p in py_files:
        unsafe += check_load_calls(p.read_text("utf-8", "replace"), p.relative_to(snap).as_posix())
    if unsafe:
        f = unsafe[0]
        raise SnapshotValidationError(f"unsafe load in {f.file}:{f.line}: {f.reason}")

    verified = False
    if expected_hashes is not None:
        extra = py_names - set(expected_hashes)
        if extra:
            raise SnapshotValidationError(f"python files not in the reviewed list: {sorted(extra)}")
        for rel, want in expected_hashes.items():
            f = snap / rel
            if not f.is_file():
                raise SnapshotValidationError(f"reviewed file missing from snapshot: {rel}")
            if hashlib.sha256(f.read_bytes()).hexdigest() != want:
                raise SnapshotValidationError(f"file differs from the reviewed bytes: {rel}")
        verified = True
    return {"snapshot_dir": str(snap), "revision": revision, "codec_filename": codec,
            "python_files": sorted(py_names), "code_hashes_verified": verified,
            "unsafe_load_findings": 0}


def install_cached_file_guard(model, snapshot_dir: Path) -> bool:
    """Make any later ``cached_file`` call in the model's remote module offline and snapshot-only.

    Belt and braces: with a local snapshot upstream never reaches ``cached_file``; if it ever did
    (e.g. a future upstream change), a lookup that is not this snapshot raises instead of silently
    resolving from ``main``. Returns False if the module exposes no ``cached_file`` to guard.
    """
    mod = sys.modules.get(type(model).__module__)
    orig = getattr(mod, "cached_file", None) if mod is not None else None
    if orig is None:
        return False
    snap = Path(snapshot_dir).resolve()

    def guarded(path_or_repo_id, filename, **kwargs):
        p = Path(str(path_or_repo_id))
        if p.is_dir() and p.resolve() == snap:
            kwargs["local_files_only"] = True
            return orig(path_or_repo_id, filename, **kwargs)
        raise RuntimeError(
            f"blocked unpinned hub lookup cached_file({str(path_or_repo_id)!r}, {filename!r}); "
            "all artifacts must come from the pinned local snapshot")

    mod.cached_file = guarded
    return True


def validate_reference_audio(path) -> Path:
    """Reference audio must be a local regular audio file (no URLs, no directories)."""
    s = str(path)
    if "://" in s:
        raise ValueError("reference audio must be a local file, not a URL")
    p = Path(s)
    if not p.is_file():
        raise ValueError(f"reference audio is not a file: {p}")
    if p.suffix.lower() not in ALLOWED_REFERENCE_SUFFIXES:
        raise ValueError(f"reference audio must be one of {ALLOWED_REFERENCE_SUFFIXES}, got {p.suffix!r}")
    size = p.stat().st_size
    if size == 0:
        raise ValueError("reference audio file is empty")
    if size > MAX_REFERENCE_AUDIO_BYTES:
        raise ValueError(
            f"reference audio exceeds the {MAX_REFERENCE_AUDIO_BYTES // (1024 * 1024)} MiB limit"
        )

    try:
        info = sf.info(str(p))
    except (RuntimeError, ValueError, OSError) as exc:
        raise ValueError("reference audio is corrupt or unreadable") from exc

    if info.samplerate <= 0 or info.frames <= 0:
        raise ValueError("reference audio has invalid sample rate or frame count")
    if info.channels < 1 or info.channels > 2:
        raise ValueError("reference audio must contain one or two channels")
    if info.duration > MAX_REFERENCE_AUDIO_SECONDS:
        raise ValueError(
            f"reference audio exceeds the {MAX_REFERENCE_AUDIO_SECONDS}-second duration limit"
        )

    try:
        with sf.SoundFile(str(p), mode="r") as audio_file:
            while True:
                block = audio_file.read(
                    REFERENCE_AUDIO_READ_FRAMES,
                    dtype="float32",
                    always_2d=True,
                )
                if block.size == 0:
                    break
                if not np.isfinite(block).all():
                    raise ValueError("reference audio contains non-finite samples")
    except ValueError:
        raise
    except (RuntimeError, OSError) as exc:
        raise ValueError("reference audio could not be decoded") from exc

    return p


class Audio8Backend(Protocol):
    """Everything that touches torch/transformers lives behind this interface."""

    def load(self) -> dict[str, Any]: ...
    def generate(self, text: str, reference_audio: Optional[Path], reference_text: Optional[str],
                 seed: Optional[int], params: SamplingParams) -> dict[str, Any]:
        """Return {'audio': 1-D float array, 'sample_rate': int, 'finished': bool|None,
        'generation_seconds': float, 'peak_vram_mb': float|None}."""
        ...
    def unload(self) -> None: ...


class TransformersBackend:
    """Real backend (Hugging Face Transformers, remote code). Needs torch + CUDA.

    Loads everything from ONE local snapshot of the pinned commit (see the note above
    ``resolve_snapshot``). ``reviewed_report`` (optional) binds the executed .py files to the
    sha256 values recorded by scripts/review_remote_code.py.
    """

    def __init__(self, revisions: Revisions, device: str = "cuda", local_files_only: bool = True,
                 cache_dir: str | None = None, reviewed_report: Path | None = None, downloader=None):
        self.rev, self.device, self.local_only = revisions, device, local_files_only
        self.cache_dir, self.reviewed_report, self.downloader = cache_dir, reviewed_report, downloader
        self.model = self.processor = None

    def load(self) -> dict[str, Any]:
        self.rev.require_ready()
        revision = self.rev.model_revision
        if self.reviewed_report is None:
            raise EngineNotAvailableError(
                "reviewed_report is required; refusing to load unverified remote code"
            )
        expected = load_reviewed_hashes(self.reviewed_report, revision)
        import torch  # noqa: PLC0415
        import transformers  # noqa: PLC0415
        from transformers import AutoModel, AutoProcessor  # noqa: PLC0415

        check_transformers_version(transformers.__version__)
        if self.device == "cuda" and not torch.cuda.is_available():
            raise EngineNotAvailableError("CUDA requested but not available")

        snap = resolve_snapshot(self.rev.model_repo, revision, local_files_only=self.local_only,
                                cache_dir=self.cache_dir, downloader=self.downloader)
        snap_info = validate_snapshot(snap, revision, expected_hashes=expected)

        # Load from the LOCAL directory, offline: config, weights, tokenizer, processor, remote code
        # and (via upstream's local-directory branch) codec.pth all come from the same commit.
        kw = dict(trust_remote_code=True, local_files_only=True)
        self.processor = AutoProcessor.from_pretrained(str(snap), **kw)
        dtype = getattr(torch, "bfloat16" if self.device == "cuda" else "float32")
        self.model = (AutoModel.from_pretrained(str(snap), dtype=dtype, use_safetensors=True, **kw)
                      .eval().to(self.device))
        guarded = install_cached_file_guard(self.model, snap)
        if not guarded:
            raise EngineNotAvailableError(
                "Audio8 cached_file guard could not be installed; refusing to use the model"
            )
        return {"model_repo": self.rev.model_repo, "model_revision": revision,
                "device": self.device, "dtype": str(dtype), "snapshot_dir": str(snap),
                "codec_filename": snap_info["codec_filename"],
                "code_hashes_verified": snap_info["code_hashes_verified"],
                "cached_file_guard_installed": guarded,
                "hub_lookup_policy": "pinned local snapshot only; offline after download"}

    def generate(self, text, reference_audio, reference_text, seed, params):
        import numpy as np  # noqa: PLC0415
        import torch  # noqa: PLC0415

        cuda = self.device == "cuda"
        kwargs: dict[str, Any] = {"text": [text], "return_tensors": "pt"}
        if reference_audio is not None:
            kwargs.update(reference_audio=[str(reference_audio)], reference_text=[reference_text or ""])
        inputs = self.processor(**kwargs)
        inputs = {k: v.to(self.device) if hasattr(v, "to") else v for k, v in inputs.items()}
        gen = torch.Generator(device=self.device).manual_seed(int(seed)) if seed is not None else None
        if cuda:
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        with torch.inference_mode():
            out = self.model.generate(
                **inputs, max_new_tokens=params.max_frames, temperature=params.temperature,
                top_p=params.top_p, top_k=params.top_k, do_sample=True,
                return_dict_in_generate=True, generator=gen)
            wav, lengths = self.model.decode_audio(out.codes)
        if cuda:
            torch.cuda.synchronize()
        seconds = time.perf_counter() - t0
        finished = getattr(out, "finished", None)
        return {
            "audio": wav[0, : int(lengths[0])].float().cpu().numpy().astype(np.float32),
            "sample_rate": int(self.model.config.codec_sample_rate),
            "finished": None if finished is None else bool(finished[0]),
            "generation_seconds": seconds,
            "peak_vram_mb": (torch.cuda.max_memory_allocated() / 2**20) if cuda else None,
        }

    def unload(self) -> None:
        self.model = self.processor = None
        try:
            import gc  # noqa: PLC0415
            import torch  # noqa: PLC0415
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass


class Audio8PersianEngine(TTSEngine):
    """One ``synthesize`` call = one chunk (<=150 chars). Chunking is the runner's job."""

    name = "audio8-persian"
    license = AUDIO8_LICENSE
    experimental = True

    def __init__(self, backend: Audio8Backend, sampling: SamplingParams | None = None):
        self.backend, self.sampling = backend, sampling or SamplingParams()
        self.load_info: dict[str, Any] = {}
        self.load_seconds: float | None = None

    def load(self) -> None:
        t0 = time.perf_counter()
        self.load_info = self.backend.load()
        self.load_seconds = time.perf_counter() - t0

    def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        text = audio8_text(request.text).strip()
        if not text:
            raise ValueError("empty text after engine adaptation")
        if len(text) > MAX_CHUNK_CHARS:
            raise ValueError(f"chunk of {len(text)} chars exceeds {MAX_CHUNK_CHARS}; chunk upstream")
        ref_text = audio8_text(request.reference_text).strip() if request.reference_text else None
        if request.reference_audio and not ref_text:
            raise ValueError("Audio8 voice cloning requires the exact reference transcript")
        if request.reference_audio is not None:
            validate_reference_audio(request.reference_audio)
        r = self.backend.generate(text, request.reference_audio, ref_text, request.seed, self.sampling)
        return SynthesisResult(
            audio=r["audio"], sample_rate=r["sample_rate"], generation_seconds=r["generation_seconds"],
            meta={"finished": r.get("finished"), "peak_vram_mb": r.get("peak_vram_mb"),
                  "engine_text": text, "sampling": self.sampling.__dict__})

    def unload(self) -> None:
        self.backend.unload()
