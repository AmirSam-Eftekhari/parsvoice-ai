"""ParsVoice adapter for the isolated, user-approved V6 + V5 subprocess runtime."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from .base import EngineNotAvailableError, EngineLicense, SynthesisRequest, SynthesisResult, TTSEngine
from .v6_config import load_v6_settings


class ChatterboxExpressiveEngine(TTSEngine):
    name = "chatterbox-persian-expressive"
    license = EngineLicense(
        "local custom checkpoint; metadata not assessed",
        "local Chatterbox runtime",
        "local voice reference and checkpoint",
        None,
        "2026-12-23",
        notes="Isolated local V6 + V5 runtime; not a catalogue commercial-clearance statement.",
    )

    PYTHON: Path | None = None
    WORKER_NAME = "v6_worker.py"
    REFERENCE: Path | None = None
    def __init__(self, project_root: Path):
        self.project_root = Path(project_root).resolve()
        self.settings = load_v6_settings(self.project_root)
        self.python_path = self.PYTHON or self.settings["python"]
        self.reference_path = self.REFERENCE or self.settings["reference"]
        self.worker_path = self.project_root / "src" / "parsvoice" / "engines" / self.WORKER_NAME
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._load_info: dict = {}

    @property
    def load_info(self) -> dict:
        return dict(self._load_info)

    def _read_event(self) -> dict:
        process = self._process
        if process is None or process.stdout is None:
            raise EngineNotAvailableError("V6 worker is not running.")
        line = process.stdout.readline()
        if not line:
            code = process.poll()
            raise EngineNotAvailableError(f"V6 worker closed its protocol stream (exit={code}).")
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise EngineNotAvailableError(f"Invalid V6 worker protocol line: {line[:300]!r}") from exc
        if not isinstance(event, dict):
            raise EngineNotAvailableError("V6 worker returned a non-object event.")
        return event

    def load(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        if self.python_path is None:
            raise EngineNotAvailableError("V6 Python is not configured. Set python in config.local.json or PARSVOICE_V6_PYTHON.")
        if not self.python_path.is_file():
            raise EngineNotAvailableError(f"V6 Python environment not found: {self.python_path}")
        for key in ("engine_dir", "checkpoint"):
            value = self.settings[key]
            if value is None or not value.exists():
                raise EngineNotAvailableError(f"V6 {key} is missing or not configured.")
        if not self.worker_path.is_file():
            raise EngineNotAvailableError(f"V6 worker script not found: {self.worker_path}")
        self._process = subprocess.Popen(
            [str(self.python_path), str(self.worker_path)],
            cwd=str(self.project_root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={
                **os.environ,
                "PYTHONIOENCODING": "utf-8",
                "PYTHONUTF8": "1",
                "PARSVOICE_V6_ENGINE_DIR": str(self.settings["engine_dir"]),
                "PARSVOICE_V6_CHECKPOINT": str(self.settings["checkpoint"]),
            },
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        try:
            event = self._read_event()
            if event.get("event") != "ready":
                raise EngineNotAvailableError(
                    f"V6 worker failed to initialize: {event.get('error', event)}"
                )
            self._load_info = {
                "engine": self.name,
                "runtime": str(self.python_path),
                "sample_rate": int(event["sample_rate"]),
                "normalizer": event.get("normalizer"),
                "chunk_chars": event.get("chunk_chars"),
                "reference_audio": str(self.reference_path) if self.reference_path else None,
                "worker_pid": self._process.pid,
            }
        except Exception:
            self.unload()
            raise

    def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        import numpy as np
        import soundfile as sf

        with self._lock:
            process = self._process
            if process is None or process.poll() is not None or process.stdin is None:
                raise EngineNotAvailableError("V6 worker is not loaded or has exited.")
            text = str(request.text)
            if not text.strip():
                raise ValueError("Synthesis text must not be empty.")

            reference_path = Path(request.reference_audio).expanduser().resolve()
            if not reference_path.is_file():
                raise ValueError(f"Reference audio does not exist: {reference_path}")
            if reference_path.stat().st_size <= 0 or reference_path.stat().st_size > 50 * 1024 * 1024:
                raise ValueError("Reference audio must be between zero and 50 MiB.")

            output_path = Path(tempfile.gettempdir()) / f"parsvoice-v6-{uuid.uuid4().hex}.wav"
            payload = {
                "text_b64": base64.b64encode(text.encode("utf-8")).decode("ascii"),
                "output_path": str(output_path),
                "reference_audio": str(reference_path),
                "seed": int(request.seed) if request.seed is not None else 20261220,
            }
            started = time.perf_counter()
            try:
                process.stdin.write(json.dumps(payload, ensure_ascii=True) + "\n")
                process.stdin.flush()
                event = self._read_event()
                if event.get("event") != "result":
                    raise RuntimeError(f"V6 synthesis failed: {event.get('error', event)}")
                reported_path = Path(event.get("output_path", ""))
                if reported_path.resolve() != output_path.resolve():
                    raise RuntimeError("V6 worker returned an unexpected output path.")
                if not output_path.is_file():
                    raise RuntimeError("V6 worker reported success but produced no WAV file.")

                audio, sample_rate = sf.read(str(output_path), dtype="float32", always_2d=False)
                audio = np.asarray(audio, dtype=np.float32).reshape(-1)
                if audio.size == 0 or not np.isfinite(audio).all():
                    raise RuntimeError("V6 worker produced empty or non-finite audio.")
                if int(sample_rate) != int(event.get("sample_rate", -1)):
                    raise RuntimeError("V6 worker sample-rate metadata does not match the WAV.")
                return SynthesisResult(
                    audio=audio,
                    sample_rate=int(sample_rate),
                    generation_seconds=time.perf_counter() - started,
                    meta={
                        "annotated_text": event.get("annotated_text", ""),
                        "duration_sec": float(event.get("duration_sec", len(audio) / sample_rate)),
                        "reference_audio": str(reference_path),
                        "normalizer": "V5",
                        "chunk_chars": 135,
                        "worker_pid": process.pid,
                    },
                )
            finally:
                try:
                    output_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def unload(self) -> None:
        process, self._process = self._process, None
        self._load_info = {}
        if process is None:
            return
        try:
            if process.stdin:
                process.stdin.close()
        except OSError:
            pass
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        for stream in (process.stdout, process.stderr):
            if stream:
                try:
                    stream.close()
                except OSError:
                    pass
