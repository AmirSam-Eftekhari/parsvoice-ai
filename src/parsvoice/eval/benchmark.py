"""Benchmark runner: one end-to-end synthesis run with every measurement recorded.

Report sections are separated by how the number was obtained:
  automated_asr      : from an independent ASR transcript (can mis-hear; Persian spacing caveat)
  automated_signal   : from the waveform only (heuristic flags)
  automated_speaker  : from a speaker-embedding model
  timing_resources   : measured wall-clock / CUDA memory
  human              : ONLY from human annotation files; null until those exist
Anything not measured is null. Pass/fail only judges hard invariants (see ``pass_fail``).
"""
from __future__ import annotations

import csv
import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

import numpy as np

from ..chunking import split_text
from ..consent import ConsentRecord, validate_consent
from ..engines.base import SynthesisRequest, TTSEngine
from ..normalize import NormalizerConfig, normalize
from ..safety import disclosure_text
from .audio_checks import AudioCheckConfig, analyze_audio
from .environment import capture_environment
from .metrics import cosine_similarity, real_time_factor, score_transcript
from .pronunciation import make_annotation_template
from .ratings import make_ratings_template
from .wavio import write_wav

AsrFn = Callable[[np.ndarray, int], str]
EmbedFn = Callable[[np.ndarray, int], Sequence[float]]


@dataclass(frozen=True)
class BenchmarkConfig:
    max_chars: int = 150
    join_silence_s: float = 0.18      # same inter-chunk gap the Audio8-Persian script uses
    seed: int = 1234
    min_duration_s: float = 50.0      # 'approximately one minute' acceptance window
    max_duration_s: float = 70.0
    run_label: str = "run"


class CompletenessError(RuntimeError):
    pass


def verify_chunks(text: str, chunks: list[str]) -> None:
    if " ".join(chunks).split() != text.split():
        raise CompletenessError("chunking changed the word sequence (lost or duplicated text)")


def _asr_block(ref: str, hyp: str) -> dict:
    out = {}
    for mode in ("split", "join"):
        s = score_transcript(ref, hyp, zwnj=mode)
        out[f"zwnj_{mode}"] = {
            "wer": s.wer, "omitted_count": s.omitted_count, "omitted_words": list(s.omitted_words),
            "inserted_words": list(s.inserted_words), "substitutions": [list(x) for x in s.substitutions],
            "repeated_count": s.repeated_count, "repeated_events": [list(e) for e in s.repeated_events],
        }
    base = score_transcript(ref, hyp, "split")
    return {
        "ref_words_split": base.ref_words, "cer": base.cer,
        # lower bound over the two tokenizations: a word is only counted as a hard omission
        # / repetition if it shows up either way
        "omitted_count_lower_bound": min(out["zwnj_split"]["omitted_count"], out["zwnj_join"]["omitted_count"]),
        "repeated_count_lower_bound": min(out["zwnj_split"]["repeated_count"], out["zwnj_join"]["repeated_count"]),
        **out,
    }


def run_benchmark(
    engine: TTSEngine,
    raw_text: str,
    reference_audio: Path,
    reference_text: str,
    consent: ConsentRecord,
    out_dir: Path,
    *,
    asr: Optional[AsrFn] = None,
    embedder: Optional[EmbedFn] = None,
    reference_embedding: Optional[Sequence[float]] = None,
    normalizer_config: NormalizerConfig | None = None,
    config: BenchmarkConfig | None = None,
    audio_config: AudioCheckConfig | None = None,
    load_engine: bool = True,
) -> dict:
    cfg = config or BenchmarkConfig()
    validate_consent(consent, reference_audio)  # hard gate: no consent record, no synthesis
    out_dir = Path(out_dir)
    (out_dir / "chunks").mkdir(parents=True, exist_ok=True)

    norm = normalize(raw_text, normalizer_config)
    chunks = split_text(norm.text, cfg.max_chars)
    if not chunks:
        raise ValueError("nothing to synthesize")
    verify_chunks(norm.text, chunks)

    load_s = None
    if load_engine:
        t0 = time.perf_counter()
        engine.load()
        load_s = getattr(engine, "load_seconds", None) or (time.perf_counter() - t0)

    started = datetime.now(timezone.utc).isoformat()
    wall0 = time.perf_counter()
    pieces: list[np.ndarray] = []
    boundaries: list[int] = []
    rows: list[dict] = []
    sr: int | None = None
    cursor = 0
    for i, chunk in enumerate(chunks):
        c0 = time.perf_counter()
        res = engine.synthesize(SynthesisRequest(chunk, reference_audio, reference_text, cfg.seed + i))
        chunk_wall = time.perf_counter() - c0
        if sr is not None and res.sample_rate != sr:
            raise ValueError("engine returned inconsistent sample rates")
        sr = res.sample_rate
        a = np.asarray(res.audio, dtype=np.float32)
        if i > 0:
            gap = np.zeros(int(cfg.join_silence_s * sr), dtype=np.float32)
            pieces.append(gap)
            cursor += gap.size
            boundaries.append(cursor)
        pieces.append(a)
        cursor += a.size
        write_wav(out_dir / "chunks" / f"chunk_{i:02d}.wav", a, sr)
        row = {
            "index": i, "chars": len(chunk), "words": len(chunk.split()),
            "generation_seconds": res.generation_seconds, "wall_seconds": chunk_wall,
            "audio_seconds": a.size / sr, "rtf": real_time_factor(res.generation_seconds, a.size / sr) if a.size else None,
            "finished": res.meta.get("finished"), "peak_vram_mb": res.meta.get("peak_vram_mb"),
            "asr_text": None, "cer": None, "omitted_lower_bound": None, "repeated_lower_bound": None, "text": chunk,
        }
        if asr is not None:
            hyp = asr(a, sr)
            blk = _asr_block(chunk, hyp)
            row.update(asr_text=hyp, cer=blk["cer"], omitted_lower_bound=blk["omitted_count_lower_bound"],
                       repeated_lower_bound=blk["repeated_count_lower_bound"])
        rows.append(row)
    assert sr is not None
    joined = np.concatenate(pieces)
    wall_total = time.perf_counter() - wall0
    write_wav(out_dir / f"{cfg.run_label}.wav", joined, sr)

    gen_total = sum(r["generation_seconds"] for r in rows)
    audio_s = joined.size / sr
    vrams = [r["peak_vram_mb"] for r in rows if r["peak_vram_mb"] is not None]
    timing = {
        "load_seconds": load_s, "generation_seconds_total": gen_total, "wall_seconds_synthesis": wall_total,
        "audio_seconds": audio_s, "rtf": real_time_factor(gen_total, audio_s) if audio_s > 0 else None,
        "first_chunk_latency_s": rows[0]["generation_seconds"], "chunks": len(chunks),
        "peak_vram_mb": max(vrams) if vrams else None,
        "vram_note": None if vrams else "not measured (no CUDA memory stats from engine)",
    }

    asr_block = speaker_block = None
    if asr is not None:
        full_hyp = asr(joined, sr)
        asr_block = {"hypothesis": full_hyp, "reference": norm.text, **_asr_block(norm.text, full_hyp),
                     "caveat": "Persian compound spacing inflates word-level metrics; CER is the primary measure. "
                               "ASR misses can look like omissions: confirm by listening."}
    signal = analyze_audio(joined, sr, boundaries, audio_config)
    if embedder is not None and reference_embedding is not None:
        speaker_block = {"cosine_similarity": cosine_similarity(reference_embedding, embedder(joined, sr)),
                         "note": "comparable only within one embedding model"}

    truncated = [r["index"] for r in rows if r["finished"] is False]
    unknown_finished = all(r["finished"] is None for r in rows)

    # --- human-rating scaffolding (values stay null until real annotations exist) ---
    make_annotation_template(norm.text, out_dir / "human_pronunciation_annotations.csv")
    make_ratings_template(out_dir / "human_naturalness_ratings.csv")

    def status(ok: Optional[bool]) -> str:
        return "not_measured" if ok is None else ("pass" if ok else "fail")

    pf = {
        "consent_validated": status(True),
        "text_chunks_lossless": status(True),
        "no_generation_truncation": status(None if unknown_finished else not truncated),
        "no_omitted_words_asr": status(None if asr_block is None else asr_block["omitted_count_lower_bound"] == 0),
        "no_repeated_words_asr": status(None if asr_block is None else asr_block["repeated_count_lower_bound"] == 0),
        "duration_about_one_minute": status(cfg.min_duration_s <= audio_s <= cfg.max_duration_s),
        "no_clipping": status(not signal["flags"]["clipping"]),
        "no_non_finite_samples": status(not signal["flags"]["non_finite"]),
        "no_hard_clicks": status(not signal["flags"]["hard_clicks"]),
        "no_boundary_discontinuity_flags": status(not signal["flags"]["boundary_discontinuity"]),
        "no_long_internal_silence": status(not signal["flags"]["long_internal_silence"]),
        "speaker_similarity_measured": status(speaker_block is not None or None) if speaker_block is None else "pass",
        "vram_measured": status(bool(vrams) or None),
        "pronunciation_human_rated": "not_measured",
        "naturalness_human_rated": "not_measured",
        "watermark_applied": "not_implemented",
        "production_license_clearance": status(engine.license.commercial_ok is True) if engine.license.commercial_ok is not None else "unresolved",
    }
    report = {
        "schema": 1, "started_utc": started, "label": cfg.run_label,
        "engine": {"name": engine.name, "experimental": getattr(engine, "experimental", False),
                   "is_test_double": engine.is_test_double, "license": asdict(engine.license),
                   "load_info": getattr(engine, "load_info", None),
                   "sampling": getattr(getattr(engine, "sampling", None), "__dict__", None)},
        "production_eligible": engine.license.commercial_ok is True and not engine.is_test_double,
        "public_demo_allowed": False if engine.license.commercial_ok is not True else None,
        "disclosure": {"text_fa": disclosure_text("fa"), "text_en": disclosure_text("en")},
        "consent": {"speaker_name": consent.speaker_name, "scope": consent.scope,
                    "reference_sha256": consent.reference_sha256, "recorded_at": consent.recorded_at},
        "input": {"raw_text_chars": len(raw_text), "normalized_text": norm.text,
                  "normalizer_warnings": list(norm.warnings),
                  "ambiguous_words": [asdict(a) for a in norm.ambiguities],
                  "normalizer_config": asdict(normalizer_config or NormalizerConfig()),
                  "seed": cfg.seed, "benchmark_config": asdict(cfg)},
        "timing_resources": timing,
        "automated_asr": asr_block,
        "automated_signal": signal,
        "automated_speaker": speaker_block,
        "human": {"pronunciation_error_rate": None, "naturalness_mos": None, "prosody_mos": None,
                  "note": "fill from human_*.csv via parsvoice.eval.score_annotations / score_ratings"},
        "truncated_chunks": truncated,
        "pass_fail": pf,
        "environment": capture_environment(),
    }
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), "utf-8")
    with open(out_dir / "chunks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (out_dir / "DISCLOSURE.txt").write_text(disclosure_text("fa") + "\n" + disclosure_text("en") + "\n", "utf-8")
    return report
