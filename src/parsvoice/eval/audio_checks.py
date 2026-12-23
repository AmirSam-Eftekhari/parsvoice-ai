"""Signal-level checks on the joined output: silence, clipping, discontinuities.

These are HEURISTIC flags computed from the waveform only. They locate suspicious
spots; they do not replace listening. Thresholds are configurable and recorded in
the report so a run can be reproduced.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class AudioCheckConfig:
    clip_level: float = 0.999          # |x| at/above this counts as clipped
    frame_ms: float = 20.0
    silence_dbfs: float = -50.0        # frame RMS below this is silent
    long_silence_s: float = 0.8        # internal silences at least this long are flagged
    hard_click_jump: float = 0.5       # adjacent-sample jump (full scale = 2.0)
    boundary_jump: float = 0.10        # jump across a chunk boundary
    boundary_level_db: float = 12.0    # RMS step across a chunk boundary
    boundary_window_ms: float = 10.0


def _dbfs(x: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))) if x.size else 0.0
    return -120.0 if rms <= 1e-6 else 20.0 * np.log10(rms)


def analyze_audio(
    audio, sample_rate: int, boundaries: list[int] | None = None,
    config: AudioCheckConfig | None = None,
) -> dict:
    """``boundaries`` are sample indices where a new chunk's audio starts (the join
    points). Returns a JSON-serialisable dict."""
    cfg = config or AudioCheckConfig()
    x = np.asarray(audio, dtype=np.float64)
    out: dict = {"config": asdict(cfg), "samples": int(x.size), "sample_rate": sample_rate}
    if x.size == 0:
        return {**out, "error": "empty audio"}
    out["non_finite_samples"] = int(np.size(x) - np.count_nonzero(np.isfinite(x)))
    x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
    out["duration_s"] = x.size / sample_rate
    out["peak"] = float(np.max(np.abs(x)))
    out["rms_dbfs"] = _dbfs(x)
    clipped = int(np.count_nonzero(np.abs(x) >= cfg.clip_level))
    out["clipped_samples"] = clipped
    out["clipped_fraction"] = clipped / x.size

    # --- silence (frame RMS) ---
    fl = max(1, int(sample_rate * cfg.frame_ms / 1000))
    n = x.size // fl
    frames = x[: n * fl].reshape(n, fl) if n else np.zeros((0, fl))
    rms = np.sqrt(np.mean(frames**2, axis=1)) if n else np.array([])
    silent = (20 * np.log10(np.maximum(rms, 1e-6)) < cfg.silence_dbfs) if n else np.array([], bool)
    runs: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if silent[i]:
            j = i
            while j < n and silent[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    sec = lambda f: f * fl / sample_rate  # noqa: E731
    lead = sec(runs[0][1]) if runs and runs[0][0] == 0 else 0.0
    trail = sec(n - runs[-1][0]) if runs and runs[-1][1] == n else 0.0
    internal = [(sec(a), sec(b)) for a, b in runs if a > 0 and b < n]
    long_int = [(round(a, 3), round(b, 3)) for a, b in internal if b - a >= cfg.long_silence_s]
    out["silence"] = {
        "leading_s": lead, "trailing_s": trail,
        "silent_fraction": float(np.mean(silent)) if n else 0.0,
        "longest_internal_s": max((b - a for a, b in internal), default=0.0),
        "long_internal_silences": long_int,
    }

    # --- discontinuities ---
    d = np.abs(np.diff(x))
    hard = np.flatnonzero(d >= cfg.hard_click_jump)
    out["hard_clicks"] = {"count": int(hard.size), "first_positions_s": [round(float(p) / sample_rate, 4) for p in hard[:10]]}
    w = max(1, int(sample_rate * cfg.boundary_window_ms / 1000))
    bres = []
    for b in boundaries or []:
        if b <= 0 or b >= x.size:
            continue
        jump = float(abs(x[b] - x[b - 1]))
        before, after = x[max(0, b - w) : b], x[b : b + w]
        step = abs(_dbfs(after) - _dbfs(before))
        bres.append({
            "at_s": round(b / sample_rate, 4), "jump": jump, "level_step_db": step,
            "flag": bool(jump >= cfg.boundary_jump or (step >= cfg.boundary_level_db and min(_dbfs(after), _dbfs(before)) > -60)),
        })
    out["boundaries"] = bres
    out["flags"] = {
        "clipping": clipped > 0,
        "non_finite": out["non_finite_samples"] > 0,
        "hard_clicks": hard.size > 0,
        "long_internal_silence": bool(long_int),
        "boundary_discontinuity": any(b["flag"] for b in bres),
    }
    return out
