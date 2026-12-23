"""Run one benchmark case. ASR and speaker embedder are injected callables so
this module has no heavy dependencies and is unit-testable."""
from __future__ import annotations

import platform
import sys
from typing import Callable, Optional, Sequence

from ..chunking import split_text
from ..engines.base import SynthesisRequest, SynthesisResult, TTSEngine
from .metrics import cosine_similarity, real_time_factor, score_transcript

AsrFn = Callable[[Sequence[float], int], str]
EmbedFn = Callable[[Sequence[float], int], Sequence[float]]


def run_case(
    engine: TTSEngine,
    request: SynthesisRequest,
    asr: AsrFn,
    *,
    reference_embedding: Optional[Sequence[float]] = None,
    embedder: Optional[EmbedFn] = None,
    max_chars: int = 150,
) -> dict:
    """Synthesize chunk by chunk, transcribe the full audio, return a report.

    Metrics that were not computed are ``None``, never a placeholder number.
    """
    chunks = split_text(request.text, max_chars=max_chars)
    audio: list[float] = []
    sr: int | None = None
    gen_seconds = 0.0
    for chunk in chunks:
        res: SynthesisResult = engine.synthesize(
            SynthesisRequest(chunk, request.reference_audio, request.reference_text,
                             request.seed, request.language, request.params)
        )
        if sr is not None and res.sample_rate != sr:
            raise ValueError("engine returned inconsistent sample rates")
        sr = res.sample_rate
        audio.extend(res.audio)
        gen_seconds += res.generation_seconds
    if sr is None:
        raise ValueError("no text to synthesize")
    audio_seconds = len(audio) / sr
    score = score_transcript(request.text, asr(audio, sr))
    sim = None
    if embedder is not None and reference_embedding is not None:
        sim = cosine_similarity(reference_embedding, embedder(audio, sr))
    return {
        "engine": engine.name,
        "synthetic_test_engine": engine.is_test_double,
        "license": {"weights": engine.license.weights, "code": engine.license.code,
                    "data": engine.license.data, "commercial_ok": engine.license.commercial_ok},
        "chunks": len(chunks),
        "audio_seconds": audio_seconds,
        "generation_seconds": gen_seconds,
        "rtf": real_time_factor(gen_seconds, audio_seconds),
        "ref_words": score.ref_words,
        "wer": score.wer,
        "cer": score.cer,
        "omitted_words": list(score.omitted_words),
        "omitted_count": score.omitted_count,
        "repeated_events": [list(e) for e in score.repeated_events],
        "repeated_count": score.repeated_count,
        "speaker_similarity": sim,
        "pronunciation_error_rate": None,  # filled from human annotations
        "peak_vram_mb": None,  # filled by the GPU harness (Phase 2)
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
    }
