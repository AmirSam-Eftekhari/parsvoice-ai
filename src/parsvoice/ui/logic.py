"""UI-independent logic for the local ParsVoice studio.

Nothing here imports Gradio. The security gates live in the engine layer
(``Revisions.require_ready``, snapshot validation, cached-file guard); this module
only *reads* them to explain state to the user and never sets, bypasses or
pre-empts any of them.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from ..chunking import split_text
from ..consent import ConsentRecord, validate_consent
from ..engines.audio8 import (
    ALLOWED_REFERENCE_SUFFIXES,
    MAX_CHUNK_CHARS,
    Audio8PersianEngine,
    Revisions,
    SamplingParams,
    SnapshotValidationError,
    TransformersBackend,
    audio8_text,
    validate_reference_audio,
)
from ..engines.base import EngineNotAvailableError, SynthesisRequest
from ..normalize import Ambiguity, NormalizationError, NormalizerConfig, normalize

# ----------------------------------------------------------------------------- limits
# MAX_INPUT_CHARS is a UI-level guard introduced with the redesign (the previous UI had no
# cap); it bounds the number of GPU chunks a single click can queue. Chunk size itself is
# the engine's own MAX_CHUNK_CHARS.
MAX_INPUT_CHARS = 2000
SEED_MIN, SEED_MAX = 0, 2**31 - 1
DEFAULT_SEED = 2026
PAUSE_SECONDS = 0.18          # silence inserted between chunks (unchanged from the old UI)
DECIMAL_STYLES = ("standard", "compact")   # NormalizerConfig.decimal_style
DEFAULT_DECIMAL_STYLE = "compact"          # unchanged from the old UI
DEFAULTS = SamplingParams()                # single source of truth for default sampling values
BOUNDS = {                                  # (min, max) accepted by the UI for each parameter
    "temperature": (0.1, 1.5),
    "top_p": (0.1, 1.0),
    "top_k": (1, 100),
    "max_frames": (80, 900),
}
_SHA40 = re.compile(r"[0-9a-f]{40}")


class UserFacingError(Exception):
    """An error with a plain-Persian explanation and an optional technical detail."""

    def __init__(self, title: str, message: str, detail: str | None = None):
        super().__init__(f"{title}: {message}")
        self.title, self.message, self.detail = title, message, detail


# ----------------------------------------------------------------------------- text
@dataclass(frozen=True)
class TextPlan:
    raw_chars: int
    normalized: str
    chunks: tuple[str, ...]
    warnings: tuple[str, ...]
    ambiguities: tuple[Ambiguity, ...]
    over_limit: bool
    oversize_chunks: tuple[int, ...]   # 1-based indexes of chunks the engine would reject

    @property
    def is_empty(self) -> bool:
        return not self.chunks

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)

    @property
    def blocking_problem(self) -> str | None:
        """Plain-Persian reason this text cannot be synthesised, or None."""
        if self.raw_chars == 0:
            return "متن فارسی را وارد کنید."
        if self.over_limit:
            return f"متن بیش از حد مجاز است (حداکثر {MAX_INPUT_CHARS} نویسه)."
        if self.is_empty:
            return "پس از نرمال‌سازی متنی برای خواندن باقی نماند."
        if self.oversize_chunks:
            return "یک واژه یا عبارت بدون فاصله بیش از حد طولانی است؛ آن را کوتاه کنید."
        return None


def check_decimal_style(style: str | None) -> str:
    style = style or DEFAULT_DECIMAL_STYLE
    if style not in DECIMAL_STYLES:
        raise UserFacingError("حالت خوانش اعداد نامعتبر است",
                              "یکی از گزینه‌های «استاندارد» یا «فشرده» را انتخاب کنید.",
                              f"decimal_style={style!r}")
    return style


def plan_text(text: str | None, decimal_style: str | None = None) -> TextPlan:
    """Normalise and chunk ``text`` exactly as synthesis will (same code path)."""
    style = check_decimal_style(decimal_style)
    raw = (text or "").strip()
    if not raw:
        return TextPlan(0, "", (), (), (), False, ())
    try:
        result = normalize(raw, NormalizerConfig(decimal_style=style))
    except NormalizationError as exc:  # not reachable with the default config; kept fail-safe
        raise UserFacingError("نرمال‌سازی متن ناموفق بود", "متن را بررسی و ساده‌تر کنید.", str(exc)) from exc
    chunks = tuple(split_text(result.text, MAX_CHUNK_CHARS))
    oversize = tuple(i for i, c in enumerate(chunks, 1) if len(audio8_text(c).strip()) > MAX_CHUNK_CHARS)
    return TextPlan(len(raw), result.text, chunks, tuple(result.warnings), tuple(result.ambiguities),
                    len(raw) > MAX_INPUT_CHARS, oversize)


# ----------------------------------------------------------------------------- sampling / seed
def _finite(name: str, value: Any) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError):
        f = math.nan
    if not math.isfinite(f):
        raise UserFacingError("مقدار تنظیمات نامعتبر است", f"مقدار «{name}» باید یک عدد معتبر باشد.", f"{name}={value!r}")
    return f


def sampling_from_inputs(temperature, top_p, top_k, max_frames) -> SamplingParams:
    """Validate UI values (reject, never silently clamp) and build ``SamplingParams``."""
    vals = {"temperature": _finite("Temperature", temperature), "top_p": _finite("Top-p", top_p),
            "top_k": _finite("Top-k", top_k), "max_frames": _finite("Max frames", max_frames)}
    for key, (lo, hi) in BOUNDS.items():
        if not lo <= vals[key] <= hi:
            raise UserFacingError("مقدار تنظیمات خارج از بازه است",
                                  f"«{key}» باید بین {lo} و {hi} باشد.", f"{key}={vals[key]}")
    return SamplingParams(temperature=vals["temperature"], top_p=vals["top_p"],
                          top_k=int(vals["top_k"]), max_frames=int(vals["max_frames"]))


def seed_from_input(seed) -> int:
    f = _finite("Seed", DEFAULT_SEED if seed is None else seed)
    if f != int(f) or not SEED_MIN <= f <= SEED_MAX:
        raise UserFacingError("مقدار Seed نامعتبر است", f"Seed باید عدد صحیح بین {SEED_MIN} و {SEED_MAX} باشد.", f"seed={seed!r}")
    return int(f)


# ----------------------------------------------------------------------------- reference audio
@dataclass(frozen=True)
class CheckItem:
    state: str                 # "idle" | "ok" | "error"
    message: str
    detail: str | None = None


@dataclass(frozen=True)
class ReferenceCheck:
    provided: bool
    audio: CheckItem
    transcript: CheckItem
    consent: CheckItem

    @property
    def ready(self) -> bool:
        """True when no reference is used, or when all three requirements pass."""
        return (not self.provided) or all(i.state == "ok" for i in (self.audio, self.transcript, self.consent))


_IDLE = CheckItem("idle", "")
_CONSENT_FA = (  # (prefix of the engine's English message, Persian explanation)
    ("speaker consent not given", "در رضایت‌نامه، رضایت گوینده تأیید نشده است (consent_given باید true باشد)."),
    ("speaker name is required", "نام گوینده در رضایت‌نامه خالی است."),
    ("consent scope is required", "محدودهٔ استفاده (scope) در رضایت‌نامه خالی است."),
    ("recorded_at is not ISO 8601", "فیلد recorded_at باید تاریخ ISO 8601 باشد؛ مثل 2026-01-31T10:00:00+00:00."),
    ("reference audio not found", "فایل صوتی مرجع پیدا نشد؛ آن را دوباره بارگذاری کنید."),
    ("consent record does not match", "این رضایت‌نامه به همین فایل صوتی تعلق ندارد (هش SHA-256 فایل با رکورد مطابقت ندارد)."),
)


def _audio_check(path: Path) -> CheckItem:
    try:
        validate_reference_audio(path)
    except ValueError as exc:
        exts = "، ".join(s.lstrip(".").upper() for s in ALLOWED_REFERENCE_SUFFIXES)
        if "must be one of" in str(exc):
            return CheckItem("error", f"فرمت فایل پشتیبانی نمی‌شود؛ فقط {exts} پذیرفته می‌شود.", str(exc))
        return CheckItem("error", "فایل صوتی مرجع معتبر نیست؛ آن را دوباره بارگذاری کنید.", str(exc))
    return CheckItem("ok", "فایل صوتی معتبر است.")


def _consent_check(consent_json: str, audio_path: Path) -> CheckItem:
    if not (consent_json or "").strip():
        return CheckItem("error", "محتوای رضایت‌نامه (JSON) را وارد کنید؛ بدون آن صدای مرجع استفاده نمی‌شود.")
    try:
        record = ConsentRecord.from_json(consent_json)
    except (ValueError, TypeError, KeyError) as exc:
        return CheckItem("error", "ساختار JSON رضایت‌نامه معتبر نیست؛ کل محتوای فایل .consent.json را بدون تغییر جای‌گذاری کنید.",
                         f"{type(exc).__name__}: {exc}")
    try:
        validate_consent(record, audio_path)
    except Exception as exc:  # ConsentError, OSError while hashing
        msg = str(exc)
        fa = next((p for prefix, p in _CONSENT_FA if msg.startswith(prefix)), "رضایت‌نامه معتبر نیست.")
        return CheckItem("error", fa, f"{type(exc).__name__}: {msg}")
    return CheckItem("ok", "رضایت‌نامه معتبر است و با هش فایل مطابقت دارد.")


def check_reference(audio_path: str | os.PathLike | None, transcript: str | None,
                    consent_json: str | None) -> ReferenceCheck:
    """Validate the optional reference inputs with the *engine's own* validators."""
    if not audio_path:
        return ReferenceCheck(False, _IDLE, _IDLE, _IDLE)
    path = Path(audio_path)
    audio = _audio_check(path)
    t_ok = bool((transcript or "").strip())
    transcript_item = (CheckItem("ok", "متن مرجع وارد شده است.") if t_ok else
                       CheckItem("error", "متن دقیق گفتهٔ فایل مرجع را وارد کنید؛ مدل به آن نیاز دارد."))
    consent = _consent_check(consent_json or "", path)
    return ReferenceCheck(True, audio, transcript_item, consent)


# ----------------------------------------------------------------------------- engine status
@dataclass(frozen=True)
class EngineStatus:
    state: str   # ready | loading | ready_to_load | blocked | unpinned | config_error | load_failed
    title: str
    message: str
    detail: str | None = None
    load_info: dict = field(default_factory=dict)

    @property
    def can_load(self) -> bool:
        return self.state in ("ready_to_load", "load_failed")

    @property
    def can_generate(self) -> bool:
        return self.state == "ready"


LOADING_STATUS = EngineStatus("loading", "در حال بارگذاری مدل…",
                              "اعتبارسنجی اسنپ‌شات و انتقال مدل به GPU ممکن است زمان‌بر باشد؛ صفحه را نبندید.")


def gate_status(revisions_path: Path) -> EngineStatus:
    """Read-only view of the pin/review gate, using the real ``Revisions.require_ready``."""
    try:
        rev = Revisions.from_file(revisions_path)
    except (OSError, ValueError, KeyError) as exc:
        return EngineStatus("config_error", "فایل نسخه‌ها خوانده نشد",
                            "فایل envs/audio8/revisions.json پیدا نشد یا ساختار معتبر ندارد.",
                            f"{type(exc).__name__}: {exc}")
    try:
        rev.require_ready()
    except EngineNotAvailableError as exc:
        if not _SHA40.fullmatch(rev.model_revision or ""):
            return EngineStatus("unpinned", "نسخهٔ مدل پین نشده است",
                                "model_revision باید یک هش کامل ۴۰ نویسه‌ای باشد (scripts/pin_revisions.py).", str(exc))
        return EngineStatus("blocked", "بارگذاری مدل عمداً مسدود است",
                            "بررسی انسانی کد remote هنوز در envs/audio8/revisions.json ثبت نشده است. "
                            "این رابط آن را هرگز خودکار ثبت نمی‌کند؛ پس از خواندن کد، مسئول پروژه باید آن را دستی ثبت کند.",
                            str(exc))
    return EngineStatus("ready_to_load", "مدل بارگذاری نشده است",
                        "پین نسخه و ثبت بررسی کد برقرار است. اعتبارسنجی اسنپ‌شات و فایل‌های مدل هنگام بارگذاری انجام می‌شود.")


def explain_exception(exc: BaseException) -> UserFacingError:
    """Translate an engine/runtime exception into a plain-Persian message, keeping the raw detail."""
    if isinstance(exc, UserFacingError):
        return exc
    name, msg = type(exc).__name__, str(exc)
    detail = f"{name}: {msg}"
    low = msg.lower()
    if name == "OutOfMemoryError" or "out of memory" in low:
        return UserFacingError("حافظهٔ GPU کافی نیست",
                               "برنامه‌های دیگرِ مصرف‌کنندهٔ GPU را ببندید، متن را کوتاه‌تر کنید یا Max frames را کم کنید.", detail)
    if isinstance(exc, ImportError):
        return UserFacingError("وابستگی لازم نصب نیست",
                               "torch و transformers باید در محیط جداگانهٔ envs/audio8 نصب باشند.", detail)
    if isinstance(exc, SnapshotValidationError):
        return UserFacingError("اسنپ‌شات مدل پذیرفته نشد",
                               "اعتبارسنجی ایستای فایل‌های مدل رد شد و بارگذاری برای ایمنی متوقف شد.", detail)
    if isinstance(exc, EngineNotAvailableError):
        if "CUDA" in msg:
            return UserFacingError("CUDA در دسترس نیست", "درایور و نسخهٔ PyTorch سازگار با کارت گرافیک را بررسی کنید.", detail)
        if "transformers" in low and "range" in low:
            return UserFacingError("نسخهٔ transformers سازگار نیست",
                                   "از محیط جداگانهٔ envs/audio8 (transformers نسخهٔ 4.57.x) استفاده کنید.", detail)
        if "model_revision" in msg:
            return UserFacingError("نسخهٔ مدل پین نشده است", "scripts/pin_revisions.py را اجرا کنید.", detail)
        if "reviewed" in low:
            return UserFacingError("بررسی کد remote ثبت نشده است", "بارگذاری تا ثبت دستیِ بررسی مسدود می‌ماند.", detail)
        return UserFacingError("موتور در دسترس نیست", "گزارش فنی را ببینید.", detail)
    if name in ("LocalEntryNotFoundError", "OfflineModeIsEnabled") or isinstance(exc, FileNotFoundError):
        return UserFacingError("فایل‌های مدل در حافظهٔ محلی پیدا نشد",
                               "مدل باید قبلاً طبق docs/RUNBOOK.md دانلود شده باشد؛ این برنامه عمداً به اینترنت وصل نمی‌شود.", detail)
    if isinstance(exc, ValueError):
        return UserFacingError("موتور ورودی را نپذیرفت", "ورودی‌ها را بررسی کنید.", detail)
    return UserFacingError("خطای غیرمنتظره", "جزئیات فنی را ببینید و در صورت تکرار گزارش دهید.", detail)


def _default_engine_factory(root: Path) -> Callable[[], Audio8PersianEngine]:
    """Identical construction to the original app: CUDA, offline, optional reviewed-bytes report."""
    def factory() -> Audio8PersianEngine:
        revisions = Revisions.from_file(root / "envs/audio8/revisions.json")
        report = root / "reviews/audio8/report.json"
        backend = TransformersBackend(revisions, device="cuda", local_files_only=True,
                                      reviewed_report=report if report.is_file() else None)
        return Audio8PersianEngine(backend)
    return factory


class EngineRuntime:
    """Owns the (single) engine instance and its lifecycle. Thread-safe.

    ``engine.load()`` is where every security gate runs; this class never calls the gates
    itself and never swallows their errors, it only reports them.
    """

    def __init__(self, root: Path, engine_factory: Callable[[], Any] | None = None):
        self.root = Path(root)
        self.revisions_path = self.root / "envs/audio8/revisions.json"
        self._factory = engine_factory or _default_engine_factory(self.root)
        self._engine: Any = None
        self._load_info: dict = {}
        self._loading = False
        self._error: UserFacingError | None = None
        self._state_lock = threading.Lock()
        self._load_lock = threading.Lock()
        self.generate_lock = threading.Lock()
        self._system: dict | None = None

    @property
    def engine(self):
        return self._engine

    def status(self) -> EngineStatus:
        with self._state_lock:
            if self._engine is not None:
                return EngineStatus("ready", "موتور آماده است",
                                    "مدل روی GPU بارگذاری شده و تولید گفتار فعال است.", None, dict(self._load_info))
            if self._loading:
                return LOADING_STATUS
            error = self._error
        gate = gate_status(self.revisions_path)
        if error is not None and gate.state == "ready_to_load":
            return EngineStatus("load_failed", error.title, error.message, error.detail)
        return gate

    def load(self) -> EngineStatus:
        """Load the engine (idempotent). Failures are recorded, not raised."""
        if not self._load_lock.acquire(blocking=False):
            return self.status()
        try:
            if self._engine is not None:
                return self.status()
            with self._state_lock:
                self._loading, self._error = True, None
            engine = None
            t0 = time.perf_counter()
            try:
                engine = self._factory()
                engine.load()
            except Exception as exc:  # noqa: BLE001 - reported to the user with full detail
                if engine is not None:
                    try:
                        engine.unload()
                    except Exception:  # noqa: BLE001
                        pass
                with self._state_lock:
                    self._error = explain_exception(exc)
            else:
                info = {**getattr(engine, "load_info", {}), "load_seconds": round(time.perf_counter() - t0, 2)}
                with self._state_lock:
                    self._engine, self._load_info = engine, info
            finally:
                with self._state_lock:
                    self._loading = False
            return self.status()
        finally:
            self._load_lock.release()

    def system_info(self, refresh: bool = False) -> dict:
        """Environment facts, captured once (imports torch if installed, so call off the UI thread)."""
        if self._system is None or refresh:
            try:
                from ..eval.environment import capture_environment  # noqa: PLC0415
                self._system = capture_environment()
            except Exception as exc:  # noqa: BLE001 - diagnostics must never break the UI
                self._system = {"error": f"{type(exc).__name__}: {exc}"}
        return self._system


def gpu_summary(env: dict | None) -> dict | None:
    """Only facts that are actually reported by torch / nvidia-smi; None when nothing is available."""
    if not env:
        return None
    tc = env.get("torch_cuda") or {}
    smi = env.get("nvidia_smi") or {}
    name = tc.get("device_name") or smi.get("name")
    if not name:
        return None
    out = {"name": name}
    if tc.get("total_vram_mb"):
        out["vram_mb"] = tc["total_vram_mb"]
    elif smi.get("memory_total"):
        out["vram_text"] = smi["memory_total"]
    if smi.get("driver"):
        out["driver"] = smi["driver"]
    if tc.get("cuda_available") is not None:
        out["cuda_available"] = bool(tc["cuda_available"])
    return out


# ----------------------------------------------------------------------------- generation gating
def generation_blockers(status: EngineStatus, plan: TextPlan, ref_ready: bool) -> list[str]:
    """Why the generate button is disabled right now (empty list = enabled)."""
    out: list[str] = []
    if not status.can_generate:
        out.append("موتور هنوز آماده نیست." if status.state != "loading" else "مدل در حال بارگذاری است.")
    if (reason := plan.blocking_problem):
        out.append(reason)
    if not ref_ready:
        out.append("ورودی‌های صدای مرجع کامل یا معتبر نیستند (یا فایل مرجع را حذف کنید).")
    return out


# ----------------------------------------------------------------------------- synthesis
@dataclass(frozen=True)
class SynthesisJob:
    plan: TextPlan
    reference_audio: Path | None
    reference_text: str | None
    seed: int
    sampling: SamplingParams
    decimal_style: str


@dataclass(frozen=True)
class ChunkProgress:
    done: int
    total: int
    elapsed: float


@dataclass(frozen=True)
class SynthesisOutcome:
    path: Path
    audio: Any                       # float32 numpy array (mono)
    sample_rate: int
    audio_seconds: float
    model_seconds: float
    total_seconds: float
    chunk_count: int
    seed: int
    sampling: dict
    decimal_style: str
    used_reference: bool
    peak_vram_mb: float | None
    unfinished_chunks: tuple[int, ...]   # chunks where the model hit max_frames before finishing
    warnings: tuple[str, ...]

    @property
    def rtf(self) -> float | None:
        """Real-time factor = model generation seconds / audio seconds (lower is faster)."""
        return self.model_seconds / self.audio_seconds if self.audio_seconds > 0 else None


def unique_output_path(out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = time.strftime("parsvoice_%Y%m%d_%H%M%S")
    path, n = out_dir / f"{stem}.wav", 1
    while path.exists():
        n += 1
        path = out_dir / f"{stem}_{n}.wav"
    if path.resolve().parent != out_dir.resolve():  # defence in depth: never write outside outputs/
        raise UserFacingError("مسیر خروجی نامعتبر است", "فایل فقط در پوشهٔ outputs ذخیره می‌شود.", str(path))
    return path


def iter_synthesis(runtime: EngineRuntime, job: SynthesisJob, out_dir: Path) -> Iterator[ChunkProgress | SynthesisOutcome]:
    """Synthesise every chunk, yielding progress, then the final outcome. One generation at a time."""
    import numpy as np  # noqa: PLC0415
    import soundfile as sf  # noqa: PLC0415

    engine = runtime.engine
    if engine is None or not runtime.status().can_generate:
        raise UserFacingError("موتور آماده نیست", "ابتدا موتور را بارگذاری کنید.")
    if (problem := job.plan.blocking_problem):
        raise UserFacingError("متن قابل تولید نیست", problem)
    if not runtime.generate_lock.acquire(blocking=False):
        raise UserFacingError("تولید دیگری در حال اجراست", "پس از پایان آن دوباره تلاش کنید.")
    previous = getattr(engine, "sampling", None)
    try:
        if previous is not None:          # the engine reads sampling from itself, not from the request
            engine.sampling = job.sampling
        params = dict(job.sampling.__dict__)
        started = time.perf_counter()
        sr: int | None = None
        pieces: list = []
        model_seconds, peak, unfinished = 0.0, None, []
        total = job.plan.chunk_count
        yield ChunkProgress(0, total, 0.0)
        for i, chunk in enumerate(job.plan.chunks, 1):
            req = SynthesisRequest(text=chunk, reference_audio=job.reference_audio,
                                   reference_text=job.reference_text, seed=job.seed + i - 1, params=params)
            res = engine.synthesize(req)
            audio = np.asarray(res.audio, dtype=np.float32).reshape(-1)
            if audio.size == 0 or not np.isfinite(audio).all():
                raise UserFacingError("خروجی مدل نامعتبر بود",
                                      f"قطعهٔ {i} صدای خالی یا نامعتبر تولید کرد؛ دوباره تلاش یا Seed را عوض کنید.",
                                      f"chunk={i} size={audio.size}")
            if sr is not None and res.sample_rate != sr:
                raise UserFacingError("نرخ نمونه‌برداری ناسازگار است", "قطعه‌ها نرخ نمونه‌برداری متفاوت داشتند.",
                                      f"{sr} vs {res.sample_rate}")
            sr = int(res.sample_rate)
            model_seconds += float(res.generation_seconds)
            if (v := res.meta.get("peak_vram_mb")) is not None:
                peak = max(peak or 0.0, float(v))
            if res.meta.get("finished") is False:
                unfinished.append(i)
            pieces.append(audio)
            if i < total:
                pieces.append(np.zeros(int(sr * PAUSE_SECONDS), dtype=np.float32))
            yield ChunkProgress(i, total, time.perf_counter() - started)
        full = np.clip(np.concatenate(pieces), -1.0, 1.0)
        path = unique_output_path(out_dir)
        sf.write(path, full, sr)
        yield SynthesisOutcome(
            path=path, audio=full, sample_rate=sr, audio_seconds=len(full) / sr, model_seconds=model_seconds,
            total_seconds=time.perf_counter() - started, chunk_count=total, seed=job.seed, sampling=params,
            decimal_style=job.decimal_style, used_reference=job.reference_audio is not None, peak_vram_mb=peak,
            unfinished_chunks=tuple(unfinished), warnings=job.plan.warnings)
    finally:
        if previous is not None:
            engine.sampling = previous
        runtime.generate_lock.release()


# ----------------------------------------------------------------------------- outputs folder
@dataclass(frozen=True)
class OutputFile:
    name: str
    size_bytes: int
    modified: float
    seconds: float | None


def list_recent_outputs(out_dir: Path, limit: int = 6) -> list[OutputFile]:
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        return []
    files = sorted((p for p in out_dir.glob("parsvoice_*.wav") if p.is_file()),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    result = []
    for p in files:
        try:
            import soundfile as sf  # noqa: PLC0415
            seconds = float(sf.info(str(p)).duration)
        except Exception:  # noqa: BLE001 - listing must never fail because of one bad file
            seconds = None
        st = p.stat()
        result.append(OutputFile(p.name, st.st_size, st.st_mtime, seconds))
    return result


def open_outputs_folder(out_dir: Path) -> tuple[bool, str]:
    """Open the fixed outputs directory in the OS file manager. Takes no user-supplied path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(out_dir))  # type: ignore[attr-defined]  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(out_dir)])  # noqa: S603,S607
        elif (exe := shutil.which("xdg-open")):
            subprocess.Popen([exe, str(out_dir)])  # noqa: S603
        else:
            return False, "مدیر فایل روی این سیستم پیدا نشد؛ مسیر را دستی باز کنید."
    except OSError as exc:
        return False, f"باز کردن پوشه ممکن نشد ({exc}); مسیر را دستی باز کنید."
    return True, "پوشهٔ خروجی باز شد."
