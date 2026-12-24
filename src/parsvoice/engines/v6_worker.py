"""Persistent subprocess worker for the user-approved ParsVoice V6 + V5 runtime."""
from __future__ import annotations

import base64
import contextlib
import json
import os
import sys
import traceback
from pathlib import Path

V5_DIR = Path(__file__).resolve().parent
ENGINE_DIR_VALUE = os.environ.get("PARSVOICE_V6_ENGINE_DIR")
CHECKPOINT_VALUE = os.environ.get("PARSVOICE_V6_CHECKPOINT")
if not ENGINE_DIR_VALUE or not CHECKPOINT_VALUE:
    raise RuntimeError("PARSVOICE_V6_ENGINE_DIR and PARSVOICE_V6_CHECKPOINT must be configured.")
ENGINE_DIR = Path(ENGINE_DIR_VALUE).expanduser().resolve()
CHECKPOINT = Path(CHECKPOINT_VALUE).expanduser().resolve()

for required in (V5_DIR / "persian_pronunciation.py", ENGINE_DIR / "persian_tts_engine.py",
                 CHECKPOINT):
    if not required.is_file():
        raise FileNotFoundError(f"Required V6 asset not found: {required}")

sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(V5_DIR))

import numpy as np
import soundfile as sf


def emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    try:
        with contextlib.redirect_stdout(sys.stderr):
            import persian_tts_engine as engine_module
            from persian_tts_engine import PersianCommercialTTS

            original_chunker = engine_module.chunk_persian_paragraphs

            def chunker_135(text, max_chars=105, min_chars=35):
                return original_chunker(text, max_chars=135, min_chars=min_chars)

            engine_module.chunk_persian_paragraphs = chunker_135

            engine = PersianCommercialTTS(
                t3_ckpt_path=str(CHECKPOINT),
                device="cuda",
                load_ezafe=False,
            )

        emit({"event": "ready", "sample_rate": 24000, "normalizer": "V5",
              "chunk_chars": 135})

    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        emit({"event": "startup_error", "error": f"{type(exc).__name__}: {exc}"})
        return 2

    for line in sys.stdin:
        try:
            if not line.strip():
                continue
            request = json.loads(line)
            text_b64 = request.get("text_b64")
            if not isinstance(text_b64, str) or not text_b64: raise ValueError("Missing UTF-8 Base64 text payload")
            text = base64.b64decode(text_b64, validate=True).decode("utf-8")
            output_path = request.get("output_path")
            seed = request.get("seed")
            reference_value = request.get("reference_audio")

            if not isinstance(text, str) or not text.strip():
                raise ValueError("Request text must be a non-empty string.")
            if not isinstance(output_path, str) or not output_path:
                raise ValueError("Request output_path is required.")

            if not isinstance(reference_value, str) or not reference_value.strip():
                raise ValueError("A reference_audio path is required for synthesis.")
            reference_path = Path(reference_value).expanduser().resolve()
            if not reference_path.is_file():
                raise ValueError(f"Reference audio does not exist: {reference_path}")
            if reference_path.stat().st_size <= 0 or reference_path.stat().st_size > 50 * 1024 * 1024:
                raise ValueError("Reference audio must be between zero and 50 MiB.")
            try:
                info = sf.info(str(reference_path))
            except Exception as exc:
                raise ValueError(f"Reference audio is not a readable WAV: {exc}") from exc
            if info.frames <= 0 or info.samplerate <= 0 or info.channels not in (1, 2):
                raise ValueError("Reference audio must contain valid mono or stereo audio.")
            if info.duration > 30:
                raise ValueError("Reference audio must be 30 seconds or shorter.")

            with contextlib.redirect_stdout(sys.stderr):
                audio, annotated = engine.synthesize(
                    text=text,
                    audio_prompt_path=str(reference_path),
                    exaggeration=0.62,
                    cfg_weight=0.50,
                    temperature=0.58,
                    repetition_penalty=1.6,
                    min_p=0.05,
                    auto_ezafe=False,
                    seed=seed,
                    return_annotated=True,
                )

            audio = np.asarray(audio, dtype=np.float32).reshape(-1)
            if audio.size == 0 or not np.isfinite(audio).all():
                raise RuntimeError("Engine returned empty or non-finite audio.")

            destination = Path(output_path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(destination), audio, 24000, subtype="PCM_16")

            emit({
                "event": "result",
                "output_path": str(destination),
                "sample_rate": 24000,
                "samples": int(audio.size),
                "duration_sec": float(audio.size / 24000),
                "annotated_text": str(annotated),
            })

        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            emit({"event": "error", "error": f"{type(exc).__name__}: {exc}"})

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
